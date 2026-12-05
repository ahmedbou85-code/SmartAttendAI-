import hmac
from functools import wraps

from flask import current_app, request

from app.utils import json_error


def api_key_required(config_name):
    """Exige l'en-tête X-API-Key égal à la valeur de config_name."""
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            expected = current_app.config.get(config_name) or ""
            if not expected:
                return json_error("Clé API non configurée sur le serveur", 503)
            provided = request.headers.get("X-API-Key", "")
            if not hmac.compare_digest(provided.encode(), expected.encode()):
                return json_error("Clé API invalide", 401)
            return f(*args, **kwargs)
        return wrapper
    return decorator