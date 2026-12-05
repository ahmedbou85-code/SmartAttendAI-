import re
from datetime import date, timedelta

from flask import jsonify

_YEAR_RE = re.compile(r"^(\d{4})\s*[/\-]\s*(\d{4})$")


def json_error(message, status=400):
    return jsonify({"status": "error", "message": message}), status


def normalize_academic_year(value):
    """Accepte '2026/2027' ou '2026-2027'. Retourne '2026/2027', ou None si invalide."""
    match = _YEAR_RE.match((value or "").strip())
    if not match:
        return None
    start, end = int(match.group(1)), int(match.group(2))
    if end != start + 1:
        return None
    return f"{start}/{end}"


def parse_positive_int(value):
    """Convertit en entier > 0, ou retourne None si impossible."""
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def like_pattern(term):
    """Échappe % et _ pour que la recherche LIKE soit littérale."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def parse_iso_date(value):
    """'2026-11-30' -> date. Retourne None si invalide ou vide."""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def format_time(value):
    """Colonne TIME de MySQL (timedelta) -> 'HH:MM'."""
    if isinstance(value, timedelta):
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{total % 3600 // 60:02d}"
    return str(value)[:5]