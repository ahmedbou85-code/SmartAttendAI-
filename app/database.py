from flask import current_app
from mysql.connector import pooling

_pool = None


def get_pool():
    global _pool
    if _pool is None:
        cfg = current_app.config
        _pool = pooling.MySQLConnectionPool(
            pool_name="smartattend_pool",
            pool_size=5,
            host=cfg["DB_HOST"],
            port=cfg["DB_PORT"],
            user=cfg["DB_USER"],
            password=cfg["DB_PASSWORD"],
            database=cfg["DB_NAME"],
        )
    return _pool


def get_connection():
    return get_pool().get_connection()


def fetch_all(query, params=None):
    """Retourne une liste de dictionnaires."""
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, params or ())
        rows = cursor.fetchall()
        cursor.close()
        return rows
    finally:
        conn.close()


def fetch_one(query, params=None):
    """Retourne un seul dictionnaire (ou None)."""
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, params or ())
        row = cursor.fetchone()
        cursor.close()
        return row
    finally:
        conn.close()


def execute(query, params=None):
    """INSERT / UPDATE / DELETE. Retourne l'id inséré si applicable."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params or ())
        conn.commit()
        last_id = cursor.lastrowid
        cursor.close()
        return last_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
def execute_count(query, params=None):
    """INSERT / UPDATE / DELETE. Retourne le nombre de lignes affectées."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params or ())
        conn.commit()
        count = cursor.rowcount
        cursor.close()
        return count
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()