import math
from datetime import timedelta

from flask import Blueprint, jsonify, render_template, request

from app.auth import roles_required
from app.database import execute, fetch_all, fetch_one
from app.utils import json_error, parse_iso_date

alerts_bp = Blueprint("alerts", __name__)

MANAGERS = ("super_admin", "admin")
ALERT_TYPES = ("unknown_face", "liveness_failed",
               "recognition_failed", "multiple_failed_attempts")
ALERT_STATUSES = ("new", "reviewed", "resolved")


@alerts_bp.route("/alerts")
@roles_required(*MANAGERS)
def alerts_page():
    return render_template("alerts.html")


@alerts_bp.route("/api/alerts")
@roles_required(*MANAGERS)
def list_alerts():
    where, params = [], []

    status = request.args.get("status")
    if status:
        if status not in ALERT_STATUSES:
            return json_error("Statut invalide", 400)
        where.append("a.alert_status = %s")
        params.append(status)

    alert_type = request.args.get("type")
    if alert_type:
        if alert_type not in ALERT_TYPES:
            return json_error("Type invalide", 400)
        where.append("a.alert_type = %s")
        params.append(alert_type)

    start = end = None
    if request.args.get("date_from"):
        start = parse_iso_date(request.args["date_from"])
        if start is None:
            return json_error("Date de début invalide", 400)
        where.append("a.alert_time >= %s")
        params.append(start)
    if request.args.get("date_to"):
        end = parse_iso_date(request.args["date_to"])
        if end is None:
            return json_error("Date de fin invalide", 400)
        where.append("a.alert_time < %s")
        params.append(end + timedelta(days=1))
    if start and end and start > end:
        return json_error("La date de début doit être avant la date de fin", 400)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    page = request.args.get("page", 1, type=int)
    per_page = max(1, min(request.args.get("per_page", 10, type=int), 100))

    total = fetch_one(
        f"SELECT COUNT(*) AS n FROM security_alerts a {where_sql}", tuple(params)
    )["n"]
    total_pages = max(1, math.ceil(total / per_page))
    page = min(max(page, 1), total_pages)

    rows = fetch_all(
        "SELECT a.alert_id, a.alert_type, a.alert_description, a.confidence, "
        "       a.alert_time, a.alert_status, "
        "       s.student_code, s.first_name, s.last_name "
        "FROM security_alerts a "
        "LEFT JOIN students s ON s.student_id = a.student_id "
        f"{where_sql} "
        "ORDER BY a.alert_time DESC, a.alert_id DESC LIMIT %s OFFSET %s",
        tuple(params) + (per_page, (page - 1) * per_page),
    )
    for r in rows:
        first, last = r.pop("first_name"), r.pop("last_name")
        r["student_name"] = f"{last} {first}" if first else None
        r["confidence"] = float(r["confidence"]) if r["confidence"] is not None else None
        r["alert_time"] = r["alert_time"].strftime("%d/%m/%Y %H:%M") if r["alert_time"] else ""

    # Compteurs globaux (indépendants des filtres)
    counts = {s: 0 for s in ALERT_STATUSES}
    for r in fetch_all("SELECT alert_status, COUNT(*) AS n "
                       "FROM security_alerts GROUP BY alert_status"):
        counts[r["alert_status"]] = r["n"]

    return jsonify({
        "alerts": rows,
        "counts": counts,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
    })


@alerts_bp.route("/api/alerts/<int:alert_id>/status", methods=["PUT"])
@roles_required(*MANAGERS)
def update_alert_status(alert_id):
    data = request.get_json(silent=True)
    status = data.get("status") if isinstance(data, dict) else None
    if status not in ALERT_STATUSES:
        return json_error("Statut invalide", 400)

    if not fetch_one("SELECT alert_id FROM security_alerts WHERE alert_id = %s",
                     (alert_id,)):
        return json_error("Alerte introuvable", 404)

    execute("UPDATE security_alerts SET alert_status = %s WHERE alert_id = %s",
            (status, alert_id))
    return jsonify({"status": "ok"})