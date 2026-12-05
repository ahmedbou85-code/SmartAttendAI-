from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, render_template

from app.auth import roles_required
from app.database import fetch_all, fetch_one

iot_bp = Blueprint("iot", __name__)

MANAGERS = ("super_admin", "admin")
EVENTS_LIMIT = 20
DATETIME_FORMAT = "%d/%m/%Y %H:%M:%S"


@iot_bp.route("/iot")
@roles_required(*MANAGERS)
def iot_page():
    return render_template("iot.html")


@iot_bp.route("/api/iot/status")
@roles_required(*MANAGERS)
def iot_status():
    now = datetime.now()
    offline_limit = now - timedelta(
        seconds=current_app.config["DEVICE_OFFLINE_SECONDS"])

    devices = fetch_all(
        "SELECT device_id, device_code, device_name, location, last_seen "
        "FROM iot_devices ORDER BY device_name, device_id"
    )
    for d in devices:
        last_seen = d["last_seen"]
        d["online"] = bool(last_seen and last_seen >= offline_limit)
        d["last_seen"] = last_seen.strftime(DATETIME_FORMAT) if last_seen else None

    events = fetch_all(
        "SELECT e.event_id, e.distance_m, e.detected_at, d.device_name "
        "FROM presence_events e "
        "JOIN iot_devices d ON d.device_id = e.device_id "
        "ORDER BY e.detected_at DESC, e.event_id DESC LIMIT %s",
        (EVENTS_LIMIT,),
    )
    for e in events:
        e["distance_m"] = float(e["distance_m"]) if e["distance_m"] is not None else None
        e["detected_at"] = e["detected_at"].strftime(DATETIME_FORMAT)

    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_count = fetch_one(
        "SELECT COUNT(*) AS n FROM presence_events WHERE detected_at >= %s",
        (start_of_day,),
    )["n"]

    return jsonify({
        "devices": devices,
        "events": events,
        "online_count": sum(1 for d in devices if d["online"]),
        "today_count": today_count,
        "offline_after_seconds": current_app.config["DEVICE_OFFLINE_SECONDS"],
    })
