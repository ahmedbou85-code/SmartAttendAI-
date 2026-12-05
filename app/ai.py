import math
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request

from app.alerts_service import create_alert
from app.api_key import api_key_required
from app.attendance_service import (
    DUPLICATE_MSG, AttendanceError, record_attendance,
)
from app.database import fetch_one
from app.stats import DAYS
from app.utils import json_error, parse_positive_int

ai_bp = Blueprint("ai", __name__)

RESULTS = ("recognized", "unknown", "no_face", "liveness_failed")
_STUDENT_SQL = ("SELECT student_id, student_code, first_name, last_name, group_id "
                "FROM students WHERE ")


def _parse_confidence(value):
    """Retourne (confiance 0-1 ou None, message_erreur)."""
    if value is None or value == "":
        return None, None
    if isinstance(value, bool):
        return None, "Confiance invalide"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None, "Confiance invalide"
    if not math.isfinite(number) or not 0 <= number <= 1:
        return None, "La confiance doit être comprise entre 0 et 1"
    return round(number, 4), None


def _find_student(data):
    """Retourne (étudiant ou None, identifiant_fourni)."""
    student_id = parse_positive_int(data.get("student_id"))
    if student_id is not None:
        return fetch_one(_STUDENT_SQL + "student_id = %s", (student_id,)), True

    code = data.get("student_code")
    code = code.strip() if isinstance(code, str) else ""
    if code:
        return fetch_one(_STUDENT_SQL + "student_code = %s", (code,)), True
    return None, False


def _student_info(s):
    return {
        "student_id": s["student_id"],
        "student_code": s["student_code"],
        "full_name": f"{s['first_name']} {s['last_name']}",
    }


def _current_schedule(group_id):
    """Séance du groupe en cours en ce moment, ou None."""
    now = datetime.now()
    current_time = now.strftime("%H:%M:%S")
    return fetch_one(
        "SELECT schedule_id FROM class_schedule "
        "WHERE group_id = %s AND day_of_week = %s "
        "  AND start_time <= %s AND end_time > %s "
        "ORDER BY start_time LIMIT 1",
        (group_id, DAYS[now.weekday()], current_time, current_time),
    )


def _alert_response(alert_type, description, student_id, confidence,
                    status="alert"):
    alert_id, created = create_alert(alert_type, description, student_id, confidence)
    return jsonify({
        "status": status,
        "alert_type": alert_type,
        "alert_id": alert_id,
        "alert_created": created,
        "message": description,
    }), (201 if created else 200)


@ai_bp.route("/api/ai/recognize", methods=["POST"])
@api_key_required("AI_API_KEY")
def recognize():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return json_error("Corps JSON invalide", 400)

    result = data.get("result")
    if result not in RESULTS:
        return json_error(
            "Résultat invalide. Valeurs acceptées : " + ", ".join(RESULTS), 400)

    confidence, error = _parse_confidence(data.get("confidence"))
    if error:
        return json_error(error, 400)

    if result == "no_face":
        return jsonify({"status": "ignored", "message": "Aucun visage détecté"})

    if result == "unknown":
        return _alert_response("unknown_face", "Visage inconnu détecté",
                               None, confidence)

    student, provided = _find_student(data)

    if result == "liveness_failed":
        description = "Échec du test de vivacité"
        if student:
            description += f" ({student['first_name']} {student['last_name']})"
        return _alert_response("liveness_failed", description,
                               student["student_id"] if student else None,
                               confidence)

    # --- result == "recognized" ---
    if not provided:
        return json_error("student_id ou student_code obligatoire", 400)
    if student is None:
        return json_error("Étudiant introuvable", 404)
    if confidence is None:
        return json_error("La confiance est obligatoire pour une reconnaissance", 400)

    threshold = current_app.config["CONFIDENCE_THRESHOLD"]
    if confidence < threshold:
        return _alert_response(
            "recognition_failed",
            f"Confiance trop faible : {confidence:.2f} (seuil {threshold:.2f})",
            student["student_id"], confidence, status="rejected")

    raw_schedule = data.get("schedule_id")
    schedule_id = parse_positive_int(raw_schedule)
    if raw_schedule not in (None, "") and schedule_id is None:
        return json_error("schedule_id invalide", 400)
    if schedule_id is None:
        current = _current_schedule(student["group_id"])
        if current is None:
            return jsonify({
                "status": "no_session",
                "message": "Aucune séance en cours pour le groupe de cet étudiant",
                "student": _student_info(student),
            })
        schedule_id = current["schedule_id"]

    now = datetime.now()
    try:
        res = record_attendance(student["student_id"], schedule_id, now.date(),
                                None, now, "face_recognition")
    except AttendanceError as e:
        if e.message == DUPLICATE_MSG:
            return jsonify({"status": "already_recorded",
                            "student": _student_info(student)})
        return json_error(e.message, e.status)

    return jsonify({
        "status": "recorded",
        "attendance_id": res["attendance_id"],
        "attendance_status": res["status"],
        "updated": res["updated"],
        "student": _student_info(student),
    }), (200 if res["updated"] else 201)