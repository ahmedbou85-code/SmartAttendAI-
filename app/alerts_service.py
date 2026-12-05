from datetime import datetime, timedelta

from flask import current_app

from app.database import execute, fetch_one

FAIL_TYPES = ("unknown_face", "liveness_failed", "recognition_failed")


def _scope(student_id):
    """Les échecs sont comptés par étudiant, ou globalement si inconnu."""
    if student_id is None:
        return "student_id IS NULL", ()
    return "student_id = %s", (student_id,)


def create_alert(alert_type, description, student_id=None, confidence=None):
    """Crée une alerte, sauf si la même vient d'être créée (anti-spam).
    Retourne (alert_id, created)."""
    cfg = current_app.config
    now = datetime.now()
    scope_sql, scope_params = _scope(student_id)

    recent = fetch_one(
        "SELECT alert_id FROM security_alerts "
        f"WHERE alert_type = %s AND alert_time >= %s AND {scope_sql} "
        "ORDER BY alert_time DESC LIMIT 1",
        (alert_type, now - timedelta(seconds=cfg["ALERT_COOLDOWN_SECONDS"]))
        + scope_params,
    )
    if recent:
        return recent["alert_id"], False

    alert_id = execute(
        "INSERT INTO security_alerts "
        "(student_id, alert_type, alert_description, confidence, alert_time) "
        "VALUES (%s, %s, %s, %s, %s)",
        (student_id, alert_type, description, confidence, now),
    )
    if alert_type in FAIL_TYPES:
        _check_repeated_failures(student_id, now)
    return alert_id, True


def _check_repeated_failures(student_id, now):
    """Crée une alerte 'multiple_failed_attempts' après trop d'échecs rapprochés."""
    cfg = current_app.config
    window = cfg["FAILED_WINDOW_MINUTES"]
    since = now - timedelta(minutes=window)
    scope_sql, scope_params = _scope(student_id)

    placeholders = ", ".join(["%s"] * len(FAIL_TYPES))
    count = fetch_one(
        "SELECT COUNT(*) AS n FROM security_alerts "
        f"WHERE alert_type IN ({placeholders}) AND alert_time >= %s AND {scope_sql}",
        FAIL_TYPES + (since,) + scope_params,
    )["n"]
    if count < cfg["MAX_FAILED_ATTEMPTS"]:
        return

    already = fetch_one(
        "SELECT alert_id FROM security_alerts "
        "WHERE alert_type = 'multiple_failed_attempts' "
        f"AND alert_time >= %s AND {scope_sql} LIMIT 1",
        (since,) + scope_params,
    )
    if already:
        return

    execute(
        "INSERT INTO security_alerts "
        "(student_id, alert_type, alert_description, alert_time) "
        "VALUES (%s, 'multiple_failed_attempts', %s, %s)",
        (student_id, f"{count} échecs de reconnaissance en {window} minutes", now),
    )