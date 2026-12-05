import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", 3306))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "smartattend_db")

    # Sécurité des sessions
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    # Règles de présence
    LATE_TOLERANCE_MINUTES = int(os.getenv("LATE_TOLERANCE_MINUTES", 10))
    ENABLE_CHECKOUT = os.getenv("ENABLE_CHECKOUT", "false").strip().lower() in (
        "1", "true", "yes", "oui",
        # Intégration IA
    )
    AI_API_KEY = os.getenv("AI_API_KEY", "")
    CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", 0.80))
    ALERT_COOLDOWN_SECONDS = int(os.getenv("ALERT_COOLDOWN_SECONDS", 30))
    MAX_FAILED_ATTEMPTS = int(os.getenv("MAX_FAILED_ATTEMPTS", 3))
    FAILED_WINDOW_MINUTES = int(os.getenv("FAILED_WINDOW_MINUTES", 5))
    
