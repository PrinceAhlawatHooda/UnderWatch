from flask import Flask, render_template, request, session, redirect
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import secrets
from datetime import date, datetime
import os
import tempfile
from ocr import process_plate

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    message = ""

    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form.get("role", "student")

        if not name or not email or not password:
            return render_template("register.html",
                                   message="Please fill in all fields.")

        if role not in ("student", "staff"):
            return render_template("register.html",
                                   message="Invalid account type.")

        hashed_password = generate_password_hash(password)

        connection = sqlite3.connect("database.db")
        cursor = connection.cursor()

        try:
            cursor.execute(
                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                (name, email, hashed_password, role)
            )

            connection.commit()
            message = "Registration successful!"

        except sqlite3.IntegrityError:
            message = "Email already registered."

        finally:
            connection.close()

    return render_template("register.html", message=message)

@app.route("/login", methods=["GET", "POST"])
def login():
    message = ""

    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        connection = sqlite3.connect("database.db")
        cursor = connection.cursor()

        cursor.execute(
            "SELECT id, name, password, role FROM users WHERE email = ? AND role IN ('student', 'staff')",
            (email,)
        )

        user = cursor.fetchone()
        connection.close()

        if user and check_password_hash(user[2], password):
            session.clear()
            session["user_id"] = user[0]
            session["name"] = user[1]
            session["role"] = user[3]

            return redirect("/student")

        message = "Invalid email or password."

    return render_template("login.html", message=message)

@app.route("/student")
def student():
    if session.get("role") not in ("student", "staff"):
        return redirect("/login")

    return render_template("student.html", name=session["name"])
@app.route("/vehicle", methods=["GET", "POST"])
def vehicle():
    if session.get("role") not in ("student", "staff"):
        return redirect("/login")

    message = ""

    if request.method == "POST":
        plate_number = "".join(request.form["plate_number"].upper().split())
        make = request.form["make"].strip()
        model = request.form["model"].strip()
        colour = request.form["colour"].strip()

        if not all([plate_number, make, model, colour]):
            return render_template("vehicle.html", message="Please fill in all fields.")

        connection = sqlite3.connect("database.db")
        cursor = connection.cursor()

        try:
            cursor.execute(
                """INSERT INTO vehicles
                (user_id, plate_number, make, model, colour)
                VALUES (?, ?, ?, ?, ?)""",
                (session["user_id"], plate_number, make, model, colour)
            )

            connection.commit()
            message = "Vehicle registered successfully!"

        except sqlite3.IntegrityError:
            message = "License plate already registered."

        finally:
            connection.close()

    return render_template("vehicle.html", message=message)
@app.route("/my_vehicles")
def my_vehicles():
    if session.get("role") not in ("student", "staff"):
        return redirect("/login")

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute(
        """SELECT plate_number, make, model, colour
        FROM vehicles WHERE user_id = ?""",
        (session["user_id"],)
    )

    vehicles = cursor.fetchall()
    connection.close()

    return render_template("my_vehicles.html", vehicles=vehicles)
@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():
    message = ""

    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        connection = sqlite3.connect("database.db")
        cursor = connection.cursor()

        cursor.execute(
            "SELECT id, name, password FROM users WHERE email = ? AND role = 'admin'",
            (email,)
        )

        user = cursor.fetchone()
        connection.close()

        if user and check_password_hash(user[2], password):
            session.clear()
            session["user_id"] = user[0]
            session["name"] = user[1]
            session["role"] = "admin"

            return redirect("/admin")

        message = "Invalid admin email or password."

    return render_template("admin_login.html", message=message)


@app.route("/admin")
def admin():
    if session.get("role") != "admin":
        return redirect("/admin_login")

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute("SELECT COUNT(*) FROM vehicles")
    total_vehicles = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM parking_logs
        WHERE exit_time IS NULL
    """)
    vehicles_inside = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM parking_logs")
    total_entries = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM parking_logs
        WHERE permit_status != 'Valid Parking Permit'
    """)
    total_violations = cursor.fetchone()[0]

    connection.close()

    return render_template(
        "admin.html",
        name=session["name"],
        total_vehicles=total_vehicles,
        vehicles_inside=vehicles_inside,
        total_entries=total_entries,
        total_violations=total_violations
    )
@app.route("/permits", methods=["GET", "POST"])
def permits():
    if session.get("role") != "admin":
        return redirect("/admin_login")

    message = ""

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    if request.method == "POST":
        vehicle_id = request.form.get("vehicle_id")
        expiry_date = request.form["expiry_date"]
        status = request.form["status"]
        issue_date = date.today().isoformat()

        cursor.execute(
            "SELECT id FROM vehicles WHERE id = ?",
            (vehicle_id,)
        )

        vehicle_exists = cursor.fetchone()

        if not vehicle_exists:
            message = "Please select a valid vehicle."

        elif expiry_date < issue_date:
            message = "Expiry date cannot be in the past."

        elif status not in ["Active", "Inactive"]:
            message = "Invalid permit status."

        else:
            cursor.execute(
                """INSERT INTO permits
                (vehicle_id, issue_date, expiry_date, status)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(vehicle_id) DO UPDATE SET
                issue_date = excluded.issue_date,
                expiry_date = excluded.expiry_date,
                status = excluded.status""",
                (vehicle_id, issue_date, expiry_date, status)
            )

            connection.commit()
            message = "Parking permit saved successfully!"

    cursor.execute(
        "SELECT id, plate_number, make FROM vehicles"
    )
    vehicles = cursor.fetchall()

    cursor.execute("""
        SELECT vehicles.plate_number,
               permits.issue_date,
               permits.expiry_date,
               permits.status
        FROM permits
        JOIN vehicles ON permits.vehicle_id = vehicles.id
    """)

    permits = cursor.fetchall()

    connection.close()

    return render_template(
        "permits.html",
        vehicles=vehicles,
        permits=permits,
        message=message
    )
def verify_permit(plate):
    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute("""
        SELECT vehicles.id, permits.issue_date,
               permits.expiry_date, permits.status
        FROM vehicles
        LEFT JOIN permits
        ON vehicles.id = permits.vehicle_id
        WHERE vehicles.plate_number = ?
    """, (plate,))

    result = cursor.fetchone()
    connection.close()

    if result is None:
        return "Unregistered Vehicle"

    if result[2] is None:
        return "No Parking Permit"

    if result[3] != "Active":
        return "Inactive Permit"

    today = date.today().isoformat()

    if result[1] > today:
        return "Permit Not Yet Valid"

    if result[2] < today:
        return "Expired Permit"

    return "Valid Parking Permit"
def record_parking(plate, action):
    if action not in ("entry", "exit"):
        return "Invalid parking action."

    permit_status = verify_permit(plate)
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    try:
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT id FROM parking_logs
            WHERE plate_number = ? AND exit_time IS NULL
        """, (plate,))

        existing_record = cursor.fetchone()

        if action == "entry":
            if existing_record:
                return "Vehicle is already inside the parking area."

            cursor.execute("""
                INSERT INTO parking_logs
                (plate_number, entry_time, permit_status)
                VALUES (?, ?, ?)
            """, (plate, current_time, permit_status))

            message = "Vehicle entry recorded successfully."

        else:
            if not existing_record:
                return "No active entry record found."

            cursor.execute("""
                UPDATE parking_logs
                SET exit_time = ?
                WHERE id = ?
            """, (current_time, existing_record[0]))

            message = "Vehicle exit recorded successfully."

        connection.commit()
        return message

    finally:
        connection.close()
@app.route("/scan", methods=["GET", "POST"])
def scan():
    if session.get("role") != "admin":
        return redirect("/admin_login")

    plate = ""
    message = ""
    original_image = ""
    processed_image = ""

    if request.method == "POST":
        image = request.files.get("image")

        if not image or not image.filename:
            message = "Please select an image."

        elif not image.filename.lower().endswith(
            (".jpg", ".jpeg", ".png")
        ):
            message = "Please upload a JPG or PNG image."

        else:
            with tempfile.TemporaryDirectory() as folder:
                image_path = os.path.join(folder, "plate_image")
                image.save(image_path)

                plate, original_image, processed_image = process_plate(
                    image_path
                )

                if plate:
                    permit_status = verify_permit(plate)
                    message = "Parking Status: " + permit_status
                else:
                    message = "No license plate detected."

    return render_template(
        "scan.html",
        plate=plate,
        message=message,
        original_image=original_image,
        processed_image=processed_image
    )
@app.route("/record_parking", methods=["POST"])
def parking_action():
    if session.get("role") != "admin":
        return redirect("/admin_login")

    plate = request.form.get("plate", "").strip().upper()
    action = request.form.get("action", "")

    if not plate or not plate.isalnum() or len(plate) > 8:
        message = "Invalid license plate number."
    else:
        message = record_parking(plate, action)

    return render_template(
        "scan.html",
        plate=plate,
        message=message,
        original_image="",
        processed_image=""
    )
@app.route("/parking_records")
def parking_records():
    if session.get("role") != "admin":
        return redirect("/admin_login")

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute("""
        SELECT plate_number, entry_time,
               exit_time, permit_status
        FROM parking_logs
        ORDER BY id DESC
    """)

    records = cursor.fetchall()
    connection.close()

    return render_template(
        "parking_records.html",
        records=records
    )
@app.route("/alerts")
def alerts():
    if session.get("role") != "admin":
        return redirect("/admin_login")

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute("""
        SELECT plate_number, entry_time,
               exit_time, permit_status
        FROM parking_logs
        WHERE permit_status != 'Valid Parking Permit'
        ORDER BY id DESC
    """)

    alerts = cursor.fetchall()
    connection.close()

    return render_template(
        "alerts.html",
        alerts=alerts
    )
@app.route("/my_permits")
def my_permits():
    if session.get("role") not in ("student", "staff"):
        return redirect("/login")

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute("""
        SELECT vehicles.plate_number,
               permits.issue_date,
               permits.expiry_date,
               permits.status
        FROM vehicles
        LEFT JOIN permits
        ON vehicles.id = permits.vehicle_id
        WHERE vehicles.user_id = ?
    """, (session["user_id"],))

    permits = cursor.fetchall()
    connection.close()

    return render_template(
        "my_permits.html",
        permits=permits,
        today=date.today().isoformat()
    )
@app.route("/my_history")
def my_history():
    if session.get("role") not in ("student", "staff"):
        return redirect("/login")

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute("""
        SELECT parking_logs.plate_number,
               parking_logs.entry_time,
               parking_logs.exit_time,
               parking_logs.permit_status
        FROM parking_logs
        JOIN vehicles
        ON parking_logs.plate_number = vehicles.plate_number
        WHERE vehicles.user_id = ?
        ORDER BY parking_logs.id DESC
    """, (session["user_id"],))

    records = cursor.fetchall()
    connection.close()

    return render_template(
        "my_history.html",
        records=records
    )
@app.route("/registered_vehicles")
def registered_vehicles():
    if session.get("role") != "admin":
        return redirect("/admin_login")

    connection = sqlite3.connect("database.db")
    cursor = connection.cursor()

    cursor.execute("""
        SELECT vehicles.plate_number,
               vehicles.make,
               vehicles.model,
               vehicles.colour,
               users.name,
               users.email
        FROM vehicles
        JOIN users
        ON vehicles.user_id = users.id
        ORDER BY vehicles.id DESC
    """)

    vehicles = cursor.fetchall()
    connection.close()

    return render_template(
        "registered_vehicles.html",
        vehicles=vehicles
    )
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=True)