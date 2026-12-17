import webbrowser
import threading
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from pathlib import Path
from datetime import date, datetime

app = Flask(__name__)
app.secret_key = "change-this-secret-key-before-deployment"

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "database" / "fitness.db"
DB_PATH.parent.mkdir(exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                activity_type TEXT NOT NULL,
                duration INTEGER NOT NULL,
                calories INTEGER NOT NULL,
                steps INTEGER DEFAULT 0,
                activity_date TEXT NOT NULL,
                notes TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE NOT NULL,
                daily_steps INTEGER DEFAULT 8000,
                daily_calories INTEGER DEFAULT 500,
                daily_minutes INTEGER DEFAULT 30,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

def login_required():
    return "user_id" in session

@app.route("/")
def home():
    return redirect(url_for("dashboard") if login_required() else url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Please complete all fields. Password must contain at least 6 characters.", "error")
            return render_template("register.html")
        try:
            with get_db() as db:
                cur = db.execute(
                    "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                    (name, email, generate_password_hash(password))
                )
                user_id = cur.lastrowid
                db.execute("INSERT INTO goals (user_id) VALUES (?)", (user_id,))
            flash("Account created successfully. Please log in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("An account with this email already exists.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

@app.route("/dashboard")
def dashboard():
    if not login_required():
        return redirect(url_for("login"))
    today = date.today().isoformat()
    with get_db() as db:
        totals = db.execute("""
            SELECT COALESCE(SUM(calories),0) calories,
                   COALESCE(SUM(steps),0) steps,
                   COALESCE(SUM(duration),0) minutes,
                   COUNT(*) workouts
            FROM activities WHERE user_id=? AND activity_date=?
        """, (session["user_id"], today)).fetchone()
        goal = db.execute("SELECT * FROM goals WHERE user_id=?", (session["user_id"],)).fetchone()
        recent = db.execute("""
            SELECT * FROM activities WHERE user_id=?
            ORDER BY activity_date DESC, id DESC LIMIT 5
        """, (session["user_id"],)).fetchall()
    return render_template("dashboard.html", totals=totals, goal=goal, recent=recent, today=today)
@app.route("/add_activity", methods=["GET", "POST"])
def add_activity():
    if not login_required():
        return redirect(url_for("login"))
    if request.method == "POST":
        activity_type = request.form.get("activity_type", "")
        duration = request.form.get("duration", type=int)
        calories = request.form.get("calories", type=int)
        steps = request.form.get("steps", type=int, default=0)
        activity_date = request.form.get("activity_date", date.today().isoformat())
        notes = request.form.get("notes", "").strip()
        allowed = {"Walking", "Running", "Cycling", "Workout", "Yoga", "Swimming", "Other"}
        try:
            datetime.strptime(activity_date, "%Y-%m-%d")
        except ValueError:
            flash("Please enter a valid date.", "error")
            return render_template("add_activity.html")
        if activity_type not in allowed or duration is None or calories is None or steps is None or duration <= 0 or calories < 0 or steps < 0:
            flash("Enter valid activity details. Duration must be above zero.", "error")
            return render_template("add_activity.html")
        with get_db() as db:
            db.execute("""
                INSERT INTO activities
                (user_id, activity_type, duration, calories, steps, activity_date, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (session["user_id"], activity_type, duration, calories, steps, activity_date, notes))
        flash("Activity saved successfully!", "success")
        return redirect(url_for("dashboard"))
    return render_template("add_activity.html", today=date.today().isoformat())
@app.route("/goals", methods=["GET", "POST"])
def goals():
    if not login_required():
        return redirect(url_for("login"))
    with get_db() as db:
        if request.method == "POST":
            steps = request.form.get("daily_steps", type=int)
            calories = request.form.get("daily_calories", type=int)
            minutes = request.form.get("daily_minutes", type=int)
            if not all(v is not None and v > 0 for v in (steps, calories, minutes)):
                flash("All goals must be positive numbers.", "error")
            else:
                db.execute("""
                    UPDATE goals SET daily_steps=?, daily_calories=?, daily_minutes=?
                    WHERE user_id=?
                """, (steps, calories, minutes, session["user_id"]))
                flash("Your goals have been updated.", "success")
                return redirect(url_for("goals"))
        goal = db.execute("SELECT * FROM goals WHERE user_id=?", (session["user_id"],)).fetchone()
    return render_template("goals.html", goal=goal)

@app.route("/history")
def history():
    if not login_required():
        return redirect(url_for("login"))
    with get_db() as db:
        activities = db.execute("""
            SELECT * FROM activities WHERE user_id=?
            ORDER BY activity_date DESC, id DESC
        """, (session["user_id"],)).fetchall()
    return render_template("history.html", activities=activities)

if __name__ == "__main__":

    threading.Timer(
        2,
        lambda: webbrowser.open(
            "http://127.0.0.1:5000/login"
        )
    ).start()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True,
        use_reloader=False
    )