import math
from datetime import datetime

from flask import Blueprint, current_app, jsonify, render_template, request

from app.attendance_service import (
    VALID_STATUSES, AttendanceError, mark_absent, record_attendance,
    update_attendance,
)
from app.auth import login_required, roles_required
from app.database import execute, fetch_all, fetch_one
from app.utils import (
    format_time, json_error, like_pattern, parse_iso_date, parse_positive_int,
)

attendance_bp = Blueprint("attendance", __name__)

ALL_ROLES = ("super_admin", "admin", "teacher")
MANAGERS = ("super_admin", "admin")

_FROM = (
    "FROM attendance a "
    "JOIN students s ON s.student_id = a.student_id "
    "JOIN class_schedule cs ON cs.schedule_id = a.schedule_id "
    "JOIN student_groups g ON g.group_id = cs.group_id "
    "JOIN modules m ON m.module_id = cs.module_id "
)


# ---------- Aides ----------

def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _parse_status(value):
    """'auto' ou vide -> None (calcul automatique). Retourne (statut, erreur)."""
    if value in (None, "", "auto"):
        return None, None
    if value in VALID_STATUSES:
        return value, None
    return None, "Statut invalide"


def _parse_time_on(day, value, label):
    """'HH:MM' -> datetime à cette date. Vide -> None. Retourne (datetime, erreur)."""
    if value in (None, ""):
        return None, None
    if not isinstance(value, str):
        return None, f"Heure de {label} invalide"
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            parsed = datetime.strptime(value.strip(), fmt).time()
            return datetime.combine(day, parsed), None
        except ValueError:
            continue
    return None, f"Heure de {label} invalide (format HH:MM)"


def _build_filters():
    """Filtres communs à la liste et aux statistiques.
    Retourne (where_sql, params, message_erreur)."""
    where, params = [], []

    q = (request.args.get("q") or "").strip()
    if q:
        pattern = like_pattern(q)
        where.append(
            "(s.student_code LIKE %s OR s.first_name LIKE %s "
            " OR s.last_name LIKE %s "
            " OR CONCAT(s.first_name, ' ', s.last_name) LIKE %s "
            " OR CONCAT(s.last_name, ' ', s.first_name) LIKE %s)"
        )
        params += [pattern] * 5

    for arg, column in (("student_id", "a.student_id"),
                        ("group_id", "cs.group_id"),
                        ("module_id", "cs.module_id")):
        value = request.args.get(arg, type=int)
        if value is not None:
            where.append(f"{column} = %s")
            params.append(value)

    status = request.args.get("status")
    if status:
        if status not in VALID_STATUSES:
            return "", [], "Statut invalide"
        where.append("a.status = %s")
        params.append(status)

    start = end = None
    if request.args.get("date_from"):
        start = parse_iso_date(request.args["date_from"])
        if start is None:
            return "", [], "Date de début invalide"
        where.append("a.attendance_date >= %s")
        params.append(start)
    if request.args.get("date_to"):
        end = parse_iso_date(request.args["date_to"])
        if end is None:
            return "", [], "Date de fin invalide"
        where.append("a.attendance_date <= %s")
        params.append(end)
    if start and end and start > end:
        return "", [], "La date de début doit être avant la date de fin"

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    return where_sql, params, None


# ---------- Page ----------

@attendance_bp.route("/attendance")
@login_required
def attendance_page():
    return render_template(
        "attendance.html",
        checkout_enabled=current_app.config["ENABLE_CHECKOUT"],
        late_tolerance=current_app.config["LATE_TOLERANCE_MINUTES"],
    )


# ---------- Lecture ----------

@attendance_bp.route("/api/attendance")
@login_required
def list_attendance():
    where_sql, params, error = _build_filters()
    if error:
        return json_error(error, 400)

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 10, type=int)
    per_page = max(1, min(per_page, 100))

    total = fetch_one(
        f"SELECT COUNT(*) AS n {_FROM}{where_sql}", tuple(params)
    )["n"]
    total_pages = max(1, math.ceil(total / per_page))
    page = min(max(page, 1), total_pages)
    offset = (page - 1) * per_page

    rows = fetch_all(
        "SELECT a.attendance_id, a.attendance_date, a.check_in_time, "
        "       a.check_out_time, a.status, a.record_method, "
        "       s.student_code, s.first_name, s.last_name, "
        "       g.group_name, m.module_code, m.module_name, "
        "       cs.start_time, cs.end_time "
        f"{_FROM}{where_sql} "
        "ORDER BY a.attendance_date DESC, cs.start_time DESC, "
        "         a.schedule_id, s.last_name, s.first_name "
        "LIMIT %s OFFSET %s",
        tuple(params) + (per_page, offset),
    )
    for r in rows:
        day = r["attendance_date"]
        r["attendance_date"] = day.isoformat()
        r["date_label"] = day.strftime("%d/%m/%Y")
        check_in, check_out = r.pop("check_in_time"), r.pop("check_out_time")
        r["check_in"] = check_in.strftime("%H:%M") if check_in else None
        r["check_out"] = check_out.strftime("%H:%M") if check_out else None
        r["start_time"] = format_time(r["start_time"])
        r["end_time"] = format_time(r["end_time"])

    return jsonify({
        "attendance": rows,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
    })


@attendance_bp.route("/api/attendance/statistics")
@login_required
def attendance_statistics():
    where_sql, params, error = _build_filters()
    if error:
        return json_error(error, 400)

    row = fetch_one(
        "SELECT COUNT(*) AS total, "
        "       COALESCE(SUM(a.status = 'present'), 0) AS present, "
        "       COALESCE(SUM(a.status = 'late'), 0) AS late, "
        "       COALESCE(SUM(a.status = 'absent'), 0) AS absent "
        f"{_FROM}{where_sql}",
        tuple(params),
    )
    total, present = int(row["total"]), int(row["present"])
    late, absent = int(row["late"]), int(row["absent"])
    rate = round((present + late) * 100 / total, 1) if total else None

    return jsonify({
        "total": total,
        "present": present,
        "late": late,
        "absent": absent,
        "attendance_rate": rate,
    })


# ---------- Écriture ----------

@attendance_bp.route("/api/attendance", methods=["POST"])
@roles_required(*ALL_ROLES)
def create_attendance():
    data = _body()

    student_id = parse_positive_int(data.get("student_id"))
    schedule_id = parse_positive_int(data.get("schedule_id"))
    day = parse_iso_date(data.get("attendance_date"))

    if student_id is None:
        return json_error("L'étudiant est obligatoire", 400)
    if schedule_id is None:
        return json_error("La séance est obligatoire", 400)
    if day is None:
        return json_error("Date invalide (format attendu : AAAA-MM-JJ)", 400)

    status, error = _parse_status(data.get("status"))
    if error:
        return json_error(error, 400)
    check_in, error = _parse_time_on(day, data.get("check_in_time"), "arrivée")
    if error:
        return json_error(error, 400)

    try:
        result = record_attendance(student_id, schedule_id, day, status,
                                   check_in, "manual")
    except AttendanceError as e:
        return json_error(e.message, e.status)

    return jsonify({
        "status": "ok",
        "attendance_id": result["attendance_id"],
        "attendance_status": result["status"],
        "updated": result["updated"],
    }), (200 if result["updated"] else 201)


@attendance_bp.route("/api/attendance/<int:attendance_id>", methods=["PUT"])
@roles_required(*ALL_ROLES)
def update_attendance_route(attendance_id):
    record = fetch_one(
        "SELECT a.attendance_id, a.attendance_date, a.check_out_time, "
        "       cs.start_time "
        "FROM attendance a "
        "JOIN class_schedule cs ON cs.schedule_id = a.schedule_id "
        "WHERE a.attendance_id = %s",
        (attendance_id,),
    )
    if not record:
        return json_error("Présence introuvable", 404)

    data = _body()
    day = record["attendance_date"]

    status, error = _parse_status(data.get("status"))
    if error:
        return json_error(error, 400)
    check_in, error = _parse_time_on(day, data.get("check_in_time"), "arrivée")
    if error:
        return json_error(error, 400)

    if current_app.config["ENABLE_CHECKOUT"]:
        check_out, error = _parse_time_on(day, data.get("check_out_time"), "départ")
        if error:
            return json_error(error, 400)
    else:
        check_out = record["check_out_time"]  # fonctionnalité désactivée : inchangé

    try:
        new_status = update_attendance(record, status, check_in, check_out)
    except AttendanceError as e:
        return json_error(e.message, e.status)

    return jsonify({"status": "ok", "attendance_status": new_status})


@attendance_bp.route("/api/attendance/<int:attendance_id>", methods=["DELETE"])
@roles_required(*MANAGERS)
def delete_attendance(attendance_id):
    if not fetch_one("SELECT attendance_id FROM attendance WHERE attendance_id = %s",
                     (attendance_id,)):
        return json_error("Présence introuvable", 404)

    execute("DELETE FROM attendance WHERE attendance_id = %s", (attendance_id,))
    return jsonify({"status": "ok"})


@attendance_bp.route("/api/attendance/mark-absent", methods=["POST"])
@roles_required(*ALL_ROLES)
def api_mark_absent():
    data = _body()
    schedule_id = parse_positive_int(data.get("schedule_id"))
    day = parse_iso_date(data.get("attendance_date"))

    if schedule_id is None:
        return json_error("La séance est obligatoire", 400)
    if day is None:
        return json_error("Date invalide (format attendu : AAAA-MM-JJ)", 400)

    try:
        marked = mark_absent(schedule_id, day)
    except AttendanceError as e:
        return json_error(e.message, e.status)

    return jsonify({"status": "ok", "marked": marked})
