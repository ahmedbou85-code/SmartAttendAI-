import math
import re

from flask import Blueprint, jsonify, render_template, request
from mysql.connector import errors as db_errors

from app.auth import login_required, roles_required
from app.database import execute, fetch_all, fetch_one
from app.utils import json_error

students_bp = Blueprint("students", __name__)

MANAGERS = ("super_admin", "admin")
CODE_DUP_MSG = "Ce code étudiant existe déjà"
EMAIL_DUP_MSG = "Cette adresse email est déjà utilisée par un autre étudiant"

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _parse_group_id(value):
    if isinstance(value, bool):
        return None
    try:
        group_id = int(value)
    except (TypeError, ValueError):
        return None
    return group_id if group_id > 0 else None


def _read_payload():
    """Lit et valide le JSON reçu. Retourne (données, message_erreur)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}

    def text(key):
        value = data.get(key)
        return value.strip() if isinstance(value, str) else ""

    code = text("student_code")
    first_name = text("first_name")
    last_name = text("last_name")
    email = text("email").lower()
    group_id = _parse_group_id(data.get("group_id"))

    if not code:
        return None, "Le code étudiant est obligatoire"
    if len(code) > 30:
        return None, "Le code étudiant ne doit pas dépasser 30 caractères"
    if not last_name:
        return None, "Le nom est obligatoire"
    if not first_name:
        return None, "Le prénom est obligatoire"
    if len(last_name) > 50 or len(first_name) > 50:
        return None, "Le nom et le prénom ne doivent pas dépasser 50 caractères"
    if email:
        if len(email) > 100:
            return None, "L'email ne doit pas dépasser 100 caractères"
        if not _EMAIL_RE.match(email):
            return None, "Adresse email invalide"
    if group_id is None:
        return None, "Le groupe est obligatoire"
    if not fetch_one("SELECT group_id FROM student_groups WHERE group_id = %s",
                     (group_id,)):
        return None, "Groupe introuvable"

    return {
        "student_code": code,
        "first_name": first_name,
        "last_name": last_name,
        # Email vide -> NULL (la colonne est UNIQUE : deux "" provoqueraient un doublon)
        "email": email or None,
        "group_id": group_id,
    }, None


def _duplicate_error(code, email, exclude_id=0):
    """Retourne un message si le code ou l'email est déjà pris, sinon None."""
    if fetch_one("SELECT student_id FROM students "
                 "WHERE student_code = %s AND student_id <> %s",
                 (code, exclude_id)):
        return CODE_DUP_MSG
    if email and fetch_one("SELECT student_id FROM students "
                           "WHERE email = %s AND student_id <> %s",
                           (email, exclude_id)):
        return EMAIL_DUP_MSG
    return None


def _duplicate_message_from_db(error):
    """Cas rare : deux requêtes simultanées. MySQL nomme la clé en cause."""
    key_part = str(error.msg).lower().split("for key")[-1]
    return EMAIL_DUP_MSG if "email" in key_part else CODE_DUP_MSG


def _like_pattern(term):
    """Échappe % et _ pour que la recherche soit littérale."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@students_bp.route("/students")
@login_required
def students_page():
    return render_template("students.html")


@students_bp.route("/api/students")
@login_required
def list_students():
    q = (request.args.get("q") or "").strip()
    group_id = request.args.get("group_id", type=int)
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 10, type=int)
    per_page = max(1, min(per_page, 100))

    where, params = [], []
    if q:
        pattern = _like_pattern(q)
        where.append(
            "(s.student_code LIKE %s OR s.first_name LIKE %s "
            " OR s.last_name LIKE %s "
            " OR CONCAT(s.first_name, ' ', s.last_name) LIKE %s "
            " OR CONCAT(s.last_name, ' ', s.first_name) LIKE %s)"
        )
        params += [pattern] * 5
    if group_id is not None:
        where.append("s.group_id = %s")
        params.append(group_id)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    total = fetch_one(
        f"SELECT COUNT(*) AS n FROM students s {where_sql}", tuple(params)
    )["n"]

    total_pages = max(1, math.ceil(total / per_page))
    page = min(max(page, 1), total_pages)
    offset = (page - 1) * per_page

    rows = fetch_all(
        "SELECT s.student_id, s.student_code, s.first_name, s.last_name, "
        "       s.email, s.group_id, g.group_name, g.academic_year, "
        "       EXISTS(SELECT 1 FROM face_embeddings f "
        "              WHERE f.student_id = s.student_id) AS has_face "
        "FROM students s "
        "JOIN student_groups g ON g.group_id = s.group_id "
        f"{where_sql} "
        "ORDER BY s.last_name, s.first_name "
        "LIMIT %s OFFSET %s",
        tuple(params) + (per_page, offset),
    )
    # On n'envoie que "visage enregistré oui/non" : jamais les données biométriques.
    for r in rows:
        r["has_face"] = bool(r["has_face"])

    return jsonify({
        "students": rows,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
    })


@students_bp.route("/api/students", methods=["POST"])
@roles_required(*MANAGERS)
def create_student():
    payload, error = _read_payload()
    if error:
        return json_error(error, 400)

    duplicate = _duplicate_error(payload["student_code"], payload["email"])
    if duplicate:
        return json_error(duplicate, 409)

    try:
        student_id = execute(
            "INSERT INTO students "
            "(student_code, first_name, last_name, email, group_id) "
            "VALUES (%s, %s, %s, %s, %s)",
            (payload["student_code"], payload["first_name"],
             payload["last_name"], payload["email"], payload["group_id"]),
        )
    except db_errors.IntegrityError as e:
        if e.errno == 1062:
            return json_error(_duplicate_message_from_db(e), 409)
        raise

    return jsonify({"status": "ok", "student_id": student_id}), 201


@students_bp.route("/api/students/<int:student_id>", methods=["PUT"])
@roles_required(*MANAGERS)
def update_student(student_id):
    if not fetch_one("SELECT student_id FROM students WHERE student_id = %s",
                     (student_id,)):
        return json_error("Étudiant introuvable", 404)

    payload, error = _read_payload()
    if error:
        return json_error(error, 400)

    duplicate = _duplicate_error(payload["student_code"], payload["email"],
                                 exclude_id=student_id)
    if duplicate:
        return json_error(duplicate, 409)

    try:
        execute(
            "UPDATE students SET student_code = %s, first_name = %s, "
            "last_name = %s, email = %s, group_id = %s "
            "WHERE student_id = %s",
            (payload["student_code"], payload["first_name"],
             payload["last_name"], payload["email"], payload["group_id"],
             student_id),
        )
    except db_errors.IntegrityError as e:
        if e.errno == 1062:
            return json_error(_duplicate_message_from_db(e), 409)
        raise

    return jsonify({"status": "ok"})


@students_bp.route("/api/students/<int:student_id>", methods=["DELETE"])
@roles_required(*MANAGERS)
def delete_student(student_id):
    if not fetch_one("SELECT student_id FROM students WHERE student_id = %s",
                     (student_id,)):
        return json_error("Étudiant introuvable", 404)

    # La clé étrangère interdit de supprimer un étudiant qui a des présences.
    # On vérifie avant pour donner un message clair.
    attendance_count = fetch_one(
        "SELECT COUNT(*) AS n FROM attendance WHERE student_id = %s",
        (student_id,),
    )["n"]
    if attendance_count:
        return json_error(
            f"Impossible de supprimer cet étudiant : {attendance_count} "
            "présence(s) enregistrée(s). L'historique des présences doit "
            "être conservé.",
            409,
        )

    try:
        # face_embeddings est supprimé automatiquement (ON DELETE CASCADE)
        # et les alertes liées gardent leur trace avec student_id = NULL.
        execute("DELETE FROM students WHERE student_id = %s", (student_id,))
    except db_errors.IntegrityError as e:
        if e.errno == 1451:
            return json_error("Impossible de supprimer : étudiant encore utilisé", 409)
        raise

    return jsonify({"status": "ok"})