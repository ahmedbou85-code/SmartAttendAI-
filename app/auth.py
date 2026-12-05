
from functools import wraps

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, session, flash
)
from werkzeug.security import check_password_hash

from app.database import fetch_one

auth = Blueprint("auth", __name__)


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped_view


def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            if "admin_id" not in session:
                return redirect(url_for("auth.login"))

            if session.get("role") not in allowed_roles:
                flash("Vous n'avez pas la permission d'accéder à cette page.", "danger")
                return redirect(url_for("main.dashboard"))

            return view(*args, **kwargs)

        return wrapped_view
    return decorator


@auth.route("/login", methods=["GET", "POST"])
def login():

    if "admin_id" in session:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Veuillez remplir tous les champs.", "danger")
            return render_template("login.html")

        admin = fetch_one(
            """
            SELECT admin_id, full_name, email, password_hash, role
            FROM admins
            WHERE email = %s
            """,
            (email,)
        )

        if admin and check_password_hash(
            admin["password_hash"], password
        ):
            session.clear()
            session["admin_id"] = admin["admin_id"]
            session["full_name"] = admin["full_name"]
            session["email"] = admin["email"]
            session["role"] = admin["role"]

            flash("Connexion réussie.", "success")
            return redirect(url_for("main.dashboard"))

        flash("Email ou mot de passe incorrect.", "danger")

    return render_template("login.html")


@auth.route("/logout")
def logout():
    session.clear()
    flash("Vous êtes déconnecté.", "success")
    return redirect(url_for("auth.login"))
