from flask import Blueprint, jsonify, render_template, request
from mysql.connector import errors as db_errors

from app.auth import login_required, roles_required
from app.database import execute, fetch_all, fetch_one
from app.utils import json_error, normalize_academic_year

groups_bp = Blueprint("groups", __name__)

MANAGERS = ("super_admin", "admin")
DUPLICATE_MSG = "Un groupe avec ce nom existe déjà"


def _read_payload():
    """Lit et valide le JSON reçu. Retourne (données, message_erreur)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}

    name = (data.get("group_name") or "").strip()
    year = normalize_academic_year(data.get("academic_year"))

    if not name:
        return None, "Le nom du groupe est obligatoire"
    if len(name) > 50:
        return None, "Le nom du groupe ne doit pas dépasser 50 caractères"
    if year is None:
        return None, "Année universitaire invalide (format attendu : 2026/2027)"
    return {"group_name": name, "academic_year": year}, None


@groups_bp.route("/groups")
@login_required
def groups_page():
    return render_template("groups.html")


@groups_bp.route("/api/groups")
@login_required
def list_groups():
    rows = fetch_all(
        "SELECT g.group_id, g.group_name, g.academic_year, g.created_at, "
        "       COUNT(s.student_id) AS student_count "
        "FROM student_groups g "
        "LEFT JOIN students s ON s.group_id = g.group_id "
        "GROUP BY g.group_id "
        "ORDER BY g.academic_year DESC, g.group_name"
    )
    for r in rows:
        r["student_count"] = int(r["student_count"])
        r["created_at"] = (r["created_at"].strftime("%d/%m/%Y")
                           if r["created_at"] else "")
    return jsonify({"groups": rows})


@groups_bp.route("/api/groups", methods=["POST"])
@roles_required(*MANAGERS)
def create_group():
    payload, error = _read_payload()
    if error:
        return json_error(error, 400)

    if fetch_one("SELECT group_id FROM student_groups WHERE group_name = %s",
                 (payload["group_name"],)):
        return json_error(DUPLICATE_MSG, 409)

    try:
        group_id = execute(
            "INSERT INTO student_groups (group_name, academic_year) "
            "VALUES (%s, %s)",
            (payload["group_name"], payload["academic_year"]),
        )
    except db_errors.IntegrityError as e:
        if e.errno == 1062:  # doublon (cas de deux requêtes simultanées)
            return json_error(DUPLICATE_MSG, 409)
        raise

    return jsonify({"status": "ok", "group_id": group_id}), 201


@groups_bp.route("/api/groups/<int:group_id>", methods=["PUT"])
@roles_required(*MANAGERS)
def update_group(group_id):
    if not fetch_one("SELECT group_id FROM student_groups WHERE group_id = %s",
                     (group_id,)):
        return json_error("Groupe introuvable", 404)

    payload, error = _read_payload()
    if error:
        return json_error(error, 400)

    if fetch_one("SELECT group_id FROM student_groups "
                 "WHERE group_name = %s AND group_id <> %s",
                 (payload["group_name"], group_id)):
        return json_error(DUPLICATE_MSG, 409)

    try:
        execute(
            "UPDATE student_groups SET group_name = %s, academic_year = %s "
            "WHERE group_id = %s",
            (payload["group_name"], payload["academic_year"], group_id),
        )
    except db_errors.IntegrityError as e:
        if e.errno == 1062:
            return json_error(DUPLICATE_MSG, 409)
        raise

    return jsonify({"status": "ok"})


@groups_bp.route("/api/groups/<int:group_id>", methods=["DELETE"])
@roles_required(*MANAGERS)
def delete_group(group_id):
    if not fetch_one("SELECT group_id FROM student_groups WHERE group_id = %s",
                     (group_id,)):
        return json_error("Groupe introuvable", 404)

    # Les clés étrangères interdisent la suppression d'un groupe encore utilisé.
    # On vérifie avant pour donner un message clair.
    usage = fetch_one(
        "SELECT "
        " (SELECT COUNT(*) FROM students WHERE group_id = %s) AS students, "
        " (SELECT COUNT(*) FROM class_schedule WHERE group_id = %s) AS schedules, "
        " (SELECT COUNT(*) FROM monthly_reports WHERE group_id = %s) AS reports",
        (group_id, group_id, group_id),
    )
    blockers = []
    if usage["students"]:
        blockers.append(f"{usage['students']} étudiant(s)")
    if usage["schedules"]:
        blockers.append(f"{usage['schedules']} séance(s) d'emploi du temps")
    if usage["reports"]:
        blockers.append(f"{usage['reports']} rapport(s)")
    if blockers:
        return json_error(
            "Impossible de supprimer ce groupe : il est encore lié à "
            + ", ".join(blockers) + ". Déplace ou supprime-les d'abord.",
            409,
        )

    try:
        execute("DELETE FROM student_groups WHERE group_id = %s", (group_id,))
    except db_errors.IntegrityError as e:
        if e.errno == 1451:  # clé étrangère
            return json_error("Impossible de supprimer : groupe encore utilisé", 409)
        raise

    return jsonify({"status": "ok"})


@groups_bp.route("/api/groups/<int:group_id>/students")
@login_required
def group_students(group_id):
    group = fetch_one(
        "SELECT group_id, group_name, academic_year "
        "FROM student_groups WHERE group_id = %s",
        (group_id,),
    )
    if not group:
        return json_error("Groupe introuvable", 404)

    students = fetch_all(
        "SELECT student_id, student_code, first_name, last_name, email "
        "FROM students WHERE group_id = %s ORDER BY last_name, first_name",
        (group_id,),
    )
    return jsonify({"group": group, "students": students})