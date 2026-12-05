
from flask import Flask, session
from config import Config

ALL_ROLES = ("super_admin", "admin", "teacher")
MANAGER_ROLES = ("super_admin", "admin")

# Les pages du menu
NAV_ITEMS = [
    {"label": "Dashboard", "path": "/dashboard", "icon": "bi-speedometer2", "roles": ALL_ROLES},
    {"label": "Étudiants", "path": "/students", "icon": "bi-people", "roles": ALL_ROLES},
    {"label": "Groupes", "path": "/groups", "icon": "bi-collection", "roles": ALL_ROLES},
    {"label": "Modules", "path": "/modules", "icon": "bi-journal-bookmark", "roles": ALL_ROLES},
    {"label": "Emplois du temps", "path": "/schedules", "icon": "bi-calendar-week", "roles": ALL_ROLES},
    {"label": "Présences", "path": "/attendance", "icon": "bi-check2-square", "roles": ALL_ROLES},
    {"label": "Alertes", "path": "/alerts", "icon": "bi-shield-exclamation", "roles": MANAGER_ROLES},
    {"label": "Rapports", "path": "/reports", "icon": "bi-file-earmark-bar-graph", "roles": ALL_ROLES},
]


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    from app.ai import ai_bp
    from app.alerts import alerts_bp
    from app.attendance import attendance_bp
    from app.auth import auth
    from app.esp32 import esp32_bp             # <- nouvelle ligne
    from app.groups import groups_bp
    from app.iot import iot_bp                 # <- nouvelle ligne
    from app.modules import modules_bp
    from app.schedules import schedules_bp
    from app.students import students_bp
    from app.routes import main
    app.register_blueprint(ai_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(auth)
    app.register_blueprint(esp32_bp)           # <- nouvelle ligne
    app.register_blueprint(groups_bp)
    app.register_blueprint(iot_bp)             # <- nouvelle ligne
    app.register_blueprint(modules_bp)
    app.register_blueprint(schedules_bp)
    app.register_blueprint(students_bp)
    app.register_blueprint(main)


    @app.context_processor
    def inject_nav():
        existing_paths = {rule.rule for rule in app.url_map.iter_rules()}
        role = session.get("role")

        items = [
            i for i in NAV_ITEMS
            if role in i["roles"] and i["path"] in existing_paths
        ]

        return {"nav_items": items}

    return app
