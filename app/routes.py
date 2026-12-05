from flask import Blueprint, jsonify, redirect, render_template, session, url_for

from app.auth import login_required
from app.database import fetch_one
from app.stats import get_dashboard_data

main = Blueprint("main", __name__)


@main.route("/")
def index():
    return redirect(url_for("main.dashboard"))


@main.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@main.route("/api/dashboard/stats")
@login_required
def dashboard_stats():
    # Les enseignants ne voient pas les alertes de sécurité
    include_alerts = session.get("role") != "teacher"
    return jsonify(get_dashboard_data(include_alerts=include_alerts))


@main.route("/api/health")
def health():
    try:
        fetch_one("SELECT 1 AS ok")
        return jsonify({"status": "ok", "database": "connected"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500