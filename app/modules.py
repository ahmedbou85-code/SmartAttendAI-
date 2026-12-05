from flask import Blueprint, jsonify, render_template, request
from mysql.connector import errors as db_errors

from app.auth import login_required, roles_required
from app.database import execute, fetch_all, fetch_one
from app.utils import json_error

modules_bp = Blueprint("modules", __name__)

MANAGERS = ("super_admin", "admin")
DUPLICATE_MSG = "Un module avec ce code existe déjà"


def _read_payload():
    """Lit et valide le JSON reçu. Retourne (données, message_erreur)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}

    def text(key):
        value = data.get(key)
        return value.strip() if isinstance(value, str) else ""

    code = text("module_code")
    name = text("module_name")
    semester = text("semester")
    description = text("description")

    if not code:
        return None, "Le code du module est obligatoire"
    if len(code) > 30:
        return None, "Le code du module ne doit pas dépasser 30 caractères"
    if not name:
        return None, "Le nom du module est obligatoire"
    if len(name) > 100:
        return None, "Le nom du module ne doit pas dépasser 100 caractères"
    if len(semester) > 20:
        return None, "Le semestre ne doit pas dépasser 20 caractères"
    if len(description) > 2000:
        return None, "La description ne doit pas dépasser 2000 caractères"

    return {
        "module_code": code,
        "module_name": name,
        # Champs facultatifs : vide -> NULL
        "semester": semester or None,
        "description": description or None,
    }, None


@modules_bp.route("/modules")
@login_required
def modules_page():
    return render_template("modules.html")


@modules_bp.route("/api/modules")
@login_required
def list_modules():
    rows = fetch_all(
        "SELECT m.module_id, m.module_code, m.module_name, m.semester, "
        "       m.description, m.created_at, "
        "       COUNT(cs.schedule_id) AS schedule_count "
        "FROM modules m "
        "LEFT JOIN class_schedule cs ON cs.module_id = m.module_id "
        "GROUP BY m.module_id "
        "ORDER BY m.module_code"
    )
    for r in rows:
        r["schedule_count"] = int(r["schedule_count"])
        r["created_at"] = (r["created_at"].strftime("%d/%m/%Y")
                           if r["created_at"] else "")
    return jsonify({"modules": rows})


@modules_bp.route("/api/modules", methods=["POST"])
@roles_required(*MANAGERS)
def create_module():
    payload, error = _read_payload()
    if error:
        return json_error(error, 400)

    if fetch_one("SELECT module_id FROM modules WHERE module_code = %s",
                 (payload["module_code"],)):
        return json_error(DUPLICATE_MSG, 409)

    try:
        module_id = execute(
            "INSERT INTO modules (module_code, module_name, semester, description) "
            "VALUES (%s, %s, %s, %s)",
            (payload["module_code"], payload["module_name"],
             payload["semester"], payload["description"]),
        )
    except db_errors.IntegrityError as e:
        if e.errno == 1062:  # deux requêtes simultanées
            return json_error(DUPLICATE_MSG, 409)
        raise

    return jsonify({"status": "ok", "module_id": module_id}), 201


@modules_bp.route("/api/modules/<int:module_id>", methods=["PUT"])
@roles_required(*MANAGERS)
def update_module(module_id):
    if not fetch_one("SELECT module_id FROM modules WHERE module_id = %s",
                     (module_id,)):
        return json_error("Module introuvable", 404)

    payload, error = _read_payload()
    if error:
        return json_error(error, 400)

    if fetch_one("SELECT module_id FROM modules "
                 "WHERE module_code = %s AND module_id <> %s",
                 (payload["module_code"], module_id)):
        return json_error(DUPLICATE_MSG, 409)

    try:
        execute(
            "UPDATE modules SET module_code = %s, module_name = %s, "
            "semester = %s, description = %s WHERE module_id = %s",
            (payload["module_code"], payload["module_name"],
             payload["semester"], payload["description"], module_id),
        )
    except db_errors.IntegrityError as e:
        if e.errno == 1062:
            return json_error(DUPLICATE_MSG, 409)
        raise

    return jsonify({"status": "ok"})


@modules_bp.route("/api/modules/<int:module_id>", methods=["DELETE"])
@roles_required(*MANAGERS)
def delete_module(module_id):
    if not fetch_one("SELECT module_id FROM modules WHERE module_id = %s",
                     (module_id,)):
        return json_error("Module introuvable", 404)

    # La clé étrangère interdit de supprimer un module utilisé dans un
    # emploi du temps. On vérifie avant pour donner un message clair.
    schedule_count = fetch_one(
        "SELECT COUNT(*) AS n FROM class_schedule WHERE module_id = %s",
        (module_id,),
    )["n"]
    if schedule_count:
        return json_error(
            f"Impossible de supprimer ce module : il est encore utilisé dans "
            f"{schedule_count} séance(s) d'emploi du temps. "
            "Supprime d'abord ces séances.",
            409,
        )

    try:
        execute("DELETE FROM modules WHERE module_id = %s", (module_id,))
    except db_errors.IntegrityError as e:
        if e.errno == 1451:  # clé étrangère
            return json_error("Impossible de supprimer : module encore utilisé", 409)
        raise

    return jsonify({"status": "ok"})