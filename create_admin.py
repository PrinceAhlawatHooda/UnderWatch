import sqlite3
from getpass import getpass
from werkzeug.security import generate_password_hash

name = "UnderWatch Admin"
email = input("Enter admin email: ").strip().lower()
admin_password = getpass("Enter admin password: ")

if not email or not admin_password:
    print("Email and password are required.")
    exit()

password = generate_password_hash(admin_password)

connection = sqlite3.connect("database.db")
cursor = connection.cursor()

try:
    cursor.execute(
        """INSERT INTO users (name, email, password, role)
        VALUES (?, ?, ?, ?)""",
        (name, email, password, "admin")
    )

    connection.commit()
    print("Admin account created successfully!")

except sqlite3.IntegrityError:
    print("Admin account already exists.")

finally:
    connection.close()