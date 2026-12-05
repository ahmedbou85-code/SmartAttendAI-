
from getpass import getpass
from werkzeug.security import generate_password_hash

from app import create_app
from app.database import fetch_one, execute

app = create_app()

with app.app_context():
    name = input("Nom complet : ").strip()
    email = input("Email : ").strip().lower()
    password = getpass("Mot de passe temporaire : ")

    if not name or not email or not password:
        print("Tous les champs sont obligatoires.")

    elif fetch_one(
        "SELECT admin_id FROM admins WHERE email = %s",
        (email,)
    ):
        print("Cet email existe déjà.")

    else:
        password_hash = generate_password_hash(password)

        execute(
            """
            INSERT INTO admins
            (full_name, email, password_hash, role)
            VALUES (%s, %s, %s, %s)
            """,
            (name, email, password_hash, "super_admin")
        )

        print("Compte super_admin créé avec succès !")
