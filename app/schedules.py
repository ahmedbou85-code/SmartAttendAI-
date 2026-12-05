import re
from datetime import timedelta

from flask import Blueprint, jsonify, render_template, request
from mysql.connector import errors as db_errors

from app.auth import login_required, roles_required
from app.database import execute, fetch_all, fetch_one
from app.utils import json_error, parse_positive_int

schedules_bp = Blueprint("schedules", __name__)

MANAGERS = ("super_admin", "admin")

DAYS_FR = {
    "Monday": "Lundi",
    "Tuesday": "Mardi",
    "Wednesday": "Mercredi",
    "Thursday": "Jeudi",
    "Friday": "Vendredi",
    "Saturday": "Samedi",
    "Sunday": "Dimanche",
}

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$")


def _normalize_time(value):
    """Accepte 'HH:MM' ou 'HH:MM:SS'. Retourne 'HH:MM:SS', ou None si invalide."""
    if not isinstance(value, str):
        return None
    match = _TIME_RE.match(value.strip())
    if not match:
        return None
    return f"{match.group(1)}:{match.group(2)}:{match.group(3) or '00'}"


def _fmt_time(value):
    """MySQL renvoie les colonnes TIME sous forme de timedelta. -> 'HH:MM'."""
    if isinstance(value, timedelta):
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{total % 3600 // 60:02d}"
    return str(value)[:5]


def _slot_text(row):
    return (f"{DAYS_FR[row['day_of_week']]} de "
            f"{_fmt_time(row['start_time'])} à {_fmt_time(row['end_time'])}")


def _read_payload():
    """Lit et valide le JSON reçu. Retourne (données, message_erreur)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}

    group_id = parse_positive_int(data.get("group_id"))
    module_id = parse_positive_int(data.get("module_id"))
    day = data.get("day_of_week")
    start = _normalize_time(data.get("start_time"))
    end = _normalize_time(data.get("end_time"))
    classroom = data.get("classroom")
    classroom = classroom.strip() if isinstance(classroom, str) else ""

    if group_id is None:
        return None, "Le groupe est obligatoire"
    if module_id is None:
        return None, "Le module est obligatoire"
    if not isinstance(day, str) or day not in DAYS_FR:
        return None, "Le jour est obligatoire"
    if start is None:
        return None, "Heure de début invalide (format HH:MM)"
    if end is None:
        return None, "Heure de fin invalide (format HH:MM)"
    if end <= start:
        return None, "L'heure de fin doit être après l'heure de début"
    if len(classroom) > 50:
        return None, "La salle ne doit pas dépasser 50 caractères"

    group = fetch_one(
        "SELECT group_id, academic_year FROM student_groups WHERE group_id = %s",
        (group_id,),
    )
    if not group:
        return None, "Groupe introuvable"
    if not fetch_one("SELECT module_id FROM modules WHERE module_id = %s",
                     (module_id,)):
        return None, "Module introuvable"

    return {
        "group_id": group_id,
        "module_id": module_id,
        "day_of_week": day,
        "start_time": start,
        "end_time": end,
        # Salle vide -> NULL
        "classroom": classroom or None,
        # L'année universitaire de la séance est celle du groupe
        "academic_year": group["academic_year"],
    }, None


def _find_conflict(p, exclude_id=0):
    """Retourne un message si la séance chevauche une autre, sinon None.
    Deux plages se chevauchent si : début_existant < fin_nouvelle
    ET fin_existante > début_nouvelle."""
    row = fetch_one(
        "SELECT cs.day_of_week, cs.start_time, cs.end_time, m.module_code "
        "FROM class_schedule cs "
        "JOIN modules m ON m.module_id = cs.module_id "
        "WHERE cs.group_id = %s AND cs.day_of_week = %s "
        "  AND cs.schedule_id <> %s "
        "  AND cs.start_time < %s AND cs.end_time > %s "
        "LIMIT 1",
        (p["group_id"], p["day_of_week"], exclude_id,
         p["end_time"], p["start_time"]),
    )
    if row:
        return (f"Conflit : ce groupe a déjà la séance {row['module_code']} "
                f"le {_slot_text(row)}")

    if p["classroom"]:
        row = fetch_one(
            "SELECT cs.day_of_week, cs.start_time, cs.end_time, "
            "       g.group_name, m.module_code "
            "FROM class_schedule cs "
            "JOIN student_groups g ON g.group_id = cs.group_id "
            "JOIN modules m ON m.module_id = cs.module_id "
            "WHERE cs.classroom = %s AND cs.academic_year = %s "
            "  AND cs.day_of_week = %s AND cs.schedule_id <> %s "
            "  AND cs.start_time < %s AND cs.end_time > %s "
            "LIMIT 1",
            (p["classroom"], p["academic_year"], p["day_of_week"],
             exclude_id, p["end_time"], p["start_time"]),
        )
        if row:
            return (f"Conflit : la salle {p['classroom']} est déjà occupée par "
                    f"le groupe {row['group_name']} ({row['module_code']}) "
                    f"le {_slot_text(row)}")
    return None


def _attendance_count(schedule_id):
    return fetch_one(
        "SELECT COUNT(*) AS n FROM attendance WHERE schedule_id = %s",
        (schedule_id,),
    )["n"]


@schedules_bp.route("/schedules")
@login_required
def schedules_page():
    return render_template("schedules.html")


@schedules_bp.route("/api/schedules")
@login_required
def list_schedules():
    group_id = request.args.get("group_id", type=int)
    module_id = request.args.get("module_id", type=int)
    day = request.args.get("day")

    where, params = [], []
    if group_id is not None:
        where.append("cs.group_id = %s")
        params.append(group_id)
    if module_id is not None:
        where.append("cs.module_id = %s")
        params.append(module_id)
    if day:
        if day not in DAYS_FR:
            return json_error("Jour invalide", 400)
        where.append("cs.day_of_week = %s")
        params.append(day)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    rows = fetch_all(
        "SELECT cs.schedule_id, cs.group_id, cs.module_id, cs.day_of_week, "
        "       cs.start_time, cs.end_time, cs.classroom, cs.academic_year, "
        "       g.group_name, m.module_code, m.module_name "
        "FROM class_schedule cs "
        "JOIN student_groups g ON g.group_id = cs.group_id "
        "JOIN modules m ON m.module_id = cs.module_id "
        f"{where_sql} "
        "ORDER BY FIELD(cs.day_of_week, 'Monday', 'Tuesday', 'Wednesday', "
        "'Thursday', 'Friday', 'Saturday', 'Sunday'), "
        "cs.start_time, g.group_name",
        tuple(params),
    )
    for r in rows:
        r["start_time"] = _fmt_time(r["start_time"])
        r["end_time"] = _fmt_time(r["end_time"])
    return jsonify({"schedules": rows})


@schedules_bp.route("/api/schedules", methods=["POST"])
@roles_required(*MANAGERS)
def create_schedule():
    payload, error = _read_payload()
    if error:
        return json_error(error, 400)

    conflict = _find_conflict(payload)
    if conflict:
        return json_error(conflict, 409)

    schedule_id = execute(
        "INSERT INTO class_schedule "
        "(group_id, module_id, day_of_week, start_time, end_time, "
        " classroom, academic_year) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (payload["group_id"], payload["module_id"], payload["day_of_week"],
         payload["start_time"], payload["end_time"], payload["classroom"],
         payload["academic_year"]),
    )
    return jsonify({"status": "ok", "schedule_id": schedule_id}), 201


@schedules_bp.route("/api/schedules/<int:schedule_id>", methods=["PUT"])
@roles_required(*MANAGERS)
def update_schedule(schedule_id):
    current = fetch_one(
        "SELECT schedule_id, group_id FROM class_schedule WHERE schedule_id = %s",
        (schedule_id,),
    )
    if not current:
        return json_error("Séance introuvable", 404)

    payload, error = _read_payload()
    if error:
        return json_error(error, 400)

    # Changer le groupe d'une séance qui a déjà des présences fausserait l'historique
    if current["group_id"] != payload["group_id"]:
        count = _attendance_count(schedule_id)
        if count:
            return json_error(
                f"Impossible de changer le groupe : cette séance a déjà "
                f"{count} présence(s) enregistrée(s). Crée plutôt une "
                "nouvelle séance pour l'autre groupe.",
                409,
            )

    conflict = _find_conflict(payload, exclude_id=schedule_id)
    if conflict:
        return json_error(conflict, 409)

    execute(
        "UPDATE class_schedule SET group_id = %s, module_id = %s, "
        "day_of_week = %s, start_time = %s, end_time = %s, "
        "classroom = %s, academic_year = %s WHERE schedule_id = %s",
        (payload["group_id"], payload["module_id"], payload["day_of_week"],
         payload["start_time"], payload["end_time"], payload["classroom"],
         payload["academic_year"], schedule_id),
    )
    return jsonify({"status": "ok"})


@schedules_bp.route("/api/schedules/<int:schedule_id>", methods=["DELETE"])
@roles_required(*MANAGERS)
def delete_schedule(schedule_id):
    if not fetch_one("SELECT schedule_id FROM class_schedule WHERE schedule_id = %s",
                     (schedule_id,)):
        return json_error("Séance introuvable", 404)

    count = _attendance_count(schedule_id)
    if count:
        return json_error(
            f"Impossible de supprimer cette séance : {count} présence(s) "
            "enregistrée(s). L'historique des présences doit être conservé.",
            409,
        )

    try:
        execute("DELETE FROM class_schedule WHERE schedule_id = %s", (schedule_id,))
    except db_errors.IntegrityError as e:
        if e.errno == 1451:  # clé étrangère
            return json_error("Impossible de supprimer : séance encore utilisée", 409)
        raise

    return jsonify({"status": "ok"})