import math
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, request

from app.api_key import api_key_required
from app.database import execute, fetch_one
from app.utils import json_error

esp32_bp = Blueprint("esp32", __name__)

MAX_DISTANCE_M = 50


def _read_device():
    """Lit le JSON et le device_code. Retourne (data, code, réponse_erreur)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, None, json_error("Corps JSON invalide", 400)

    code = data.get("device_code")
    code = code.strip() if isinstance(code, str) else ""
    if not code or len(code) > 50:
        return None, None, json_error(
            "device_code obligatoire (50 caractères maximum)", 400)
    return data, code, None


def _parse_distance(value):
    """Retourne (distance en mètres ou None, message_erreur)."""
    if value is None or value == "":
        return None, None
    if isinstance(value, bool):
        return None, "Distance invalide"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None, "Distance invalide"
    if not math.isfinite(number) or not 0 <= number <= MAX_DISTANCE_M:
        return None, f"La distance doit être comprise entre 0 et {MAX_DISTANCE_M} mètres"
    return round(number, 2), None


def _touch_device(code, now):
    """Crée l'appareil au premier contact, sinon met à jour last_seen.
    Retourne device_id."""
    execute(
        "INSERT INTO iot_devices (device_code, device_name, last_seen) "
        "VALUES (%s, %s, %s) "
        "ON DUPLICATE KEY UPDATE last_seen = VALUES(last_seen)",
        (code, code, now),
    )
    row = fetch_one("SELECT device_id FROM iot_devices WHERE device_code = %s",
                    (code,))
    return row["device_id"]


@esp32_bp.route("/api/esp32/heartbeat", methods=["POST"])
@api_key_required("ESP32_API_KEY")
def heartbeat():
    """Signal de vie de l'ESP32 : met à jour son état « en ligne »."""
    _, code, error = _read_device()
    if error is not None:
        return error
    _touch_device(code, datetime.now())
    return jsonify({"status": "ok", "device_code": code})


@esp32_bp.route("/api/esp32/presence", methods=["POST"])
@api_key_required("ESP32_API_KEY")
def presence():
    """Détection d'une personne par le capteur (topic pointage/presence)."""
    data, code, error = _read_device()
    if error is not None:
        return error

    distance, message = _parse_distance(data.get("distance_m"))
    if message:
        return json_error(message, 400)

    now = datetime.now()
    device_id = _touch_device(code, now)

    # Un capteur répète souvent la même détection tant que la personne approche.
    cooldown = current_app.config["PRESENCE_COOLDOWN_SECONDS"]
    recent = fetch_one(
        "SELECT event_id FROM presence_events "
        "WHERE device_id = %s AND detected_at >= %s LIMIT 1",
        (device_id, now - timedelta(seconds=cooldown)),
    )
    if recent:
        return jsonify({"status": "ignored", "device_code": code,
                        "message": "Détection déjà enregistrée à l'instant"})

    event_id = execute(
        "INSERT INTO presence_events (device_id, distance_m, detected_at) "
        "VALUES (%s, %s, %s)",
        (device_id, distance, now),
    )
    return jsonify({"status": "recorded", "event_id": event_id,
                    "device_code": code}), 201
