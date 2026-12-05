from datetime import date, datetime, timedelta

from flask import current_app
from mysql.connector import errors as db_errors

from app.database import execute, execute_count, fetch_one
from app.schedules import DAYS_FR
from app.stats import DAYS

VALID_STATUSES = ("present", "late", "absent")
DUPLICATE_MSG = ("Une présence existe déjà pour cet étudiant, cette séance et "
                 "cette date. Utilise « Modifier » pour la corriger.")


class AttendanceError(Exception):
    """Erreur métier : message affichable + code HTTP."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def _at(day, value):
    """Combine une date et une heure MySQL (timedelta) en datetime."""
    if isinstance(value, timedelta):
        return datetime.combine(day, datetime.min.time()) + value
    return datetime.combine(day, value)


def compute_status(schedule, check_in):
    """'present' si l'arrivée est dans la tolérance, sinon 'late'."""
    tolerance = current_app.config["LATE_TOLERANCE_MINUTES"]
    limit = _at(check_in.date(), schedule["start_time"]) + timedelta(minutes=tolerance)
    return "present" if check_in <= limit else "late"


def resolve_status(requested, schedule, check_in):
    """requested : 'present', 'late', 'absent', ou None (calcul automatique)."""
    if requested is None:
        if check_in is None:
            raise AttendanceError(
                "Indique l'heure d'arrivée pour calculer le statut automatiquement")
        return compute_status(schedule, check_in)
    return requested


def check_not_future(day):
    if day > date.today():
        raise AttendanceError("La date ne peut pas être dans le futur")


def check_time_not_future(*values):
    now = datetime.now()
    for value in values:
        if value is not None and value > now:
            raise AttendanceError("L'heure ne peut pas être dans le futur")


def check_session_day(schedule, day):
    """La date doit tomber le jour de la semaine de la séance."""
    actual = DAYS[day.weekday()]
    if actual != schedule["day_of_week"]:
        raise AttendanceError(
            f"Cette séance a lieu le {DAYS_FR[schedule['day_of_week']].lower()}, "
            f"mais la date choisie est un {DAYS_FR[actual].lower()}"
        )


def _get_schedule(schedule_id):
    schedule = fetch_one(
        "SELECT schedule_id, group_id, day_of_week, start_time, end_time "
        "FROM class_schedule WHERE schedule_id = %s",
        (schedule_id,),
    )
    if not schedule:
        raise AttendanceError("Séance introuvable", 404)
    return schedule


def record_attendance(student_id, schedule_id, day, requested_status=None,
                      check_in=None, method="manual"):
    """Enregistre une présence après tous les contrôles.
    Retourne {"attendance_id", "status", "updated"}."""
    student = fetch_one(
        "SELECT student_id, group_id FROM students WHERE student_id = %s",
        (student_id,),
    )
    if not student:
        raise AttendanceError("Étudiant introuvable", 404)

    schedule = _get_schedule(schedule_id)
    if student["group_id"] != schedule["group_id"]:
        raise AttendanceError(
            "Cet étudiant n'appartient pas au groupe de cette séance", 409)

    check_not_future(day)
    check_session_day(schedule, day)

    # Heure vide + date du jour : on prend l'heure actuelle
    if requested_status != "absent" and check_in is None and day == date.today():
        check_in = datetime.now()

    status = resolve_status(requested_status, schedule, check_in)
    if status == "absent":
        check_in = None
    else:
        check_time_not_future(check_in)

    existing = fetch_one(
        "SELECT attendance_id, status FROM attendance "
        "WHERE student_id = %s AND schedule_id = %s AND attendance_date = %s",
        (student_id, schedule_id, day),
    )
    if existing:
        # Un absent (marqué à la clôture de l'appel) peut devenir présent/retard
        if existing["status"] == "absent" and status != "absent":
            execute(
                "UPDATE attendance SET status = %s, check_in_time = %s, "
                "check_out_time = NULL, record_method = %s "
                "WHERE attendance_id = %s",
                (status, check_in, method, existing["attendance_id"]),
            )
            return {"attendance_id": existing["attendance_id"],
                    "status": status, "updated": True}
        raise AttendanceError(DUPLICATE_MSG, 409)

    try:
        attendance_id = execute(
            "INSERT INTO attendance "
            "(student_id, schedule_id, attendance_date, check_in_time, "
            " status, record_method) VALUES (%s, %s, %s, %s, %s, %s)",
            (student_id, schedule_id, day, check_in, status, method),
        )
    except db_errors.IntegrityError as e:
        if e.errno == 1062:  # deux requêtes simultanées
            raise AttendanceError(DUPLICATE_MSG, 409)
        raise

    return {"attendance_id": attendance_id, "status": status, "updated": False}


def update_attendance(record, requested_status, check_in, check_out):
    """Corrige une présence existante. record : attendance_id + start_time."""
    status = resolve_status(requested_status, record, check_in)

    if status == "absent":
        check_in = check_out = None
    else:
        check_time_not_future(check_in, check_out)
        if check_out is not None:
            if check_in is None:
                raise AttendanceError("L'heure de départ nécessite une heure d'arrivée")
            if check_out <= check_in:
                raise AttendanceError(
                    "L'heure de départ doit être après l'heure d'arrivée")

    execute(
        "UPDATE attendance SET status = %s, check_in_time = %s, "
        "check_out_time = %s WHERE attendance_id = %s",
        (status, check_in, check_out, record["attendance_id"]),
    )
    return status


def mark_absent(schedule_id, day):
    """Marque absents les étudiants du groupe sans présence pour cette séance.
    Retourne le nombre d'absents ajoutés."""
    schedule = _get_schedule(schedule_id)
    check_not_future(day)
    check_session_day(schedule, day)

    if day == date.today() and datetime.now() < _at(day, schedule["start_time"]):
        raise AttendanceError("Cette séance n'a pas encore commencé")

    try:
        return execute_count(
            "INSERT INTO attendance "
            "(student_id, schedule_id, attendance_date, status, record_method) "
            "SELECT s.student_id, %s, %s, 'absent', 'manual' "
            "FROM students s WHERE s.group_id = %s "
            "AND NOT EXISTS ("
            "  SELECT 1 FROM attendance a WHERE a.student_id = s.student_id "
            "  AND a.schedule_id = %s AND a.attendance_date = %s)",
            (schedule_id, day, schedule["group_id"], schedule_id, day),
        )
    except db_errors.IntegrityError as e:
        if e.errno == 1062:
            raise AttendanceError(
                "Des présences ont été enregistrées en même temps. Réessaie.", 409)
        raise