"""
Event Management System
-----------------------
Built with HTML, CSS, JavaScript, Python Flask and SQL.

Two database modes:
1. SQLite fallback (default) - runs immediately, no setup.
2. MySQL mode - set USE_MYSQL=1 and DB_HOST / DB_USER / DB_PASSWORD / DB_NAME.

The SQL queries are written once with "?" placeholders. For MySQL they are
converted to "%s" placeholders, which is what mysql-connector-python expects.
All queries are parameterized, so user input is never pasted into SQL text.
"""

import os
import sqlite3
from datetime import date, timedelta
from functools import wraps

from flask import (
    Flask, flash, g, redirect, render_template, request, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")

USE_MYSQL = os.environ.get("USE_MYSQL") == "1"
SQLITE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "events.db")
CATEGORIES = ["Tech", "Workshop", "Cultural", "Sports", "Seminar", "Hackathon"]


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def get_db():
    """Return one database connection per request."""
    if "db" not in g:
        if USE_MYSQL:
            import mysql.connector  # imported only when MySQL mode is on

            g.db = mysql.connector.connect(
                host=os.environ.get("DB_HOST", "localhost"),
                user=os.environ.get("DB_USER", "root"),
                password=os.environ.get("DB_PASSWORD", "software@123"),
                database=os.environ.get("DB_NAME", "event_management"),
            )
        else:
            g.db = sqlite3.connect(SQLITE_PATH)
            g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _sql(query):
    """Convert SQLite '?' placeholders to MySQL '%s' placeholders."""
    return query.replace("?", "%s") if USE_MYSQL else query


def query_all(query, params=()):
    db = get_db()
    if USE_MYSQL:
        cur = db.cursor(dictionary=True)
        cur.execute(_sql(query), params)
        rows = cur.fetchall()
        cur.close()
        return rows
    return [dict(row) for row in db.execute(_sql(query), params).fetchall()]


def query_one(query, params=()):
    rows = query_all(query, params)
    return rows[0] if rows else None


def execute(query, params=()):
    """Run an INSERT/UPDATE/DELETE and return the new row id (if any)."""
    db = get_db()
    if USE_MYSQL:
        cur = db.cursor()
        cur.execute(_sql(query), params)
        db.commit()
        last_id = cur.lastrowid
        cur.close()
        return last_id
    cur = db.execute(_sql(query), params)
    db.commit()
    return cur.lastrowid


def init_db():
    """Create tables (SQLite mode) and seed demo data if the DB is empty."""
    if USE_MYSQL:
        # In MySQL mode the tables come from schema.sql, so only seed here.
        pass
    else:
        db = sqlite3.connect(SQLITE_PATH)
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                venue TEXT NOT NULL,
                event_date TEXT NOT NULL,
                event_time TEXT NOT NULL DEFAULT '10:00',
                capacity INTEGER NOT NULL,
                price REAL NOT NULL DEFAULT 0,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                event_id INTEGER NOT NULL REFERENCES events(id),
                seats INTEGER NOT NULL DEFAULT 1,
                booked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, event_id)
            );
            """
        )
        db.commit()
        db.close()

    with app.app_context():
        # Seed a demo admin account (documented in README).
        admin = query_one("SELECT * FROM users WHERE email = ?", ("admin@example.com",))
        if not admin:
            admin_id = execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("Admin", "admin@example.com", generate_password_hash("admin123"), "admin"),
            )
        else:
            admin_id = admin["id"]

        # Seed 6 sample events, one per category, with future dates.
        if query_one("SELECT COUNT(*) AS c FROM events")["c"] == 0:
            samples = [
                ("Python & Flask Bootcamp", "Build a complete web app with Flask, templates and SQL in one hands-on day.", "Tech", "Innovation Lab, Block A", 7, "10:00", 60, 299),
                ("UI/UX Design Workshop", "Learn wireframing, colour systems and prototyping with practical exercises.", "Workshop", "Design Studio, Block B", 12, "11:00", 40, 199),
                ("Annual Cultural Fest", "Music, dance and drama performances by student teams from across the campus.", "Cultural", "Main Auditorium", 18, "17:00", 300, 0),
                ("Inter-College Cricket Tournament", "Knockout T20 tournament. Register your team and compete for the trophy.", "Sports", "College Ground", 21, "08:00", 120, 100),
                ("Career in Software Development", "Industry speakers talk about skills, internships and building a strong portfolio.", "Seminar", "Seminar Hall 2", 25, "14:00", 150, 0),
                ("24-Hour Hackathon: Build for Campus", "Form a team, pick a campus problem and ship a working prototype in 24 hours.", "Hackathon", "Computer Centre", 30, "09:00", 80, 149),
            ]
            for title, desc, cat, venue, days, time_, cap, price in samples:
                execute(
                    """INSERT INTO events
                       (title, description, category, venue, event_date, event_time, capacity, price, created_by)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (title, desc, cat, venue, (date.today() + timedelta(days=days)).isoformat(),
                     time_, cap, price, admin_id),
                )


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------
def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return query_one("SELECT * FROM users WHERE id = ?", (user_id,))


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def can_manage(event, user):
    """Only the creator of an event (or an admin) can edit/delete it."""
    return user and (user["role"] == "admin" or event["created_by"] == user["id"])


# ---------------------------------------------------------------------------
# Public pages: browse, search and filter events
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()

    query = """
        SELECT e.*, COALESCE(SUM(b.seats), 0) AS booked_seats
        FROM events e LEFT JOIN bookings b ON b.event_id = e.id
        WHERE 1 = 1
    """
    params = []
    if search:
        query += " AND e.title LIKE ?"
        params.append(f"%{search}%")
    if category in CATEGORIES:
        query += " AND e.category = ?"
        params.append(category)
    query += " GROUP BY e.id ORDER BY e.event_date ASC"

    events = query_all(query, params)
    for event in events:  # normalise date values coming back from MySQL
        event["event_date"] = str(event["event_date"])
        event["booked_seats"] = int(event["booked_seats"] or 0)
        event["seats_left"] = max(event["capacity"] - event["booked_seats"], 0)
    return render_template("index.html", events=events, categories=CATEGORIES,
                           search=search, category=category)


# ---------------------------------------------------------------------------
# Register / login / logout
# ---------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or "@" not in email or len(password) < 6:
            flash("Enter your name, a valid email and a password of at least 6 characters.", "error")
        elif query_one("SELECT id FROM users WHERE email = ?", (email,)):
            flash("An account with this email already exists. Please log in.", "error")
        else:
            user_id = execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            )
            session["user_id"] = user_id
            flash(f"Welcome, {name}! Your account is ready.", "success")
            return redirect(url_for("dashboard"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = query_one("SELECT * FROM users WHERE email = ?", (email,))
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    stats = {
        "total_events": query_one("SELECT COUNT(*) AS c FROM events")["c"],
        "total_bookings": query_one("SELECT COUNT(*) AS c FROM bookings")["c"],
        "upcoming_events": query_one(
            "SELECT COUNT(*) AS c FROM events WHERE event_date >= ?", (date.today().isoformat(),)
        )["c"],
        "seats_filled": int(query_one("SELECT COALESCE(SUM(seats), 0) AS c FROM bookings")["c"] or 0),
        "my_events": query_one("SELECT COUNT(*) AS c FROM events WHERE created_by = ?", (user["id"],))["c"],
        "my_bookings": query_one("SELECT COUNT(*) AS c FROM bookings WHERE user_id = ?", (user["id"],))["c"],
    }
    my_events = query_all(
        "SELECT * FROM events WHERE created_by = ? ORDER BY event_date ASC", (user["id"],)
    )
    for event in my_events:
        event["event_date"] = str(event["event_date"])
    return render_template("dashboard.html", stats=stats, my_events=my_events)


# ---------------------------------------------------------------------------
# Create / edit / delete events
# ---------------------------------------------------------------------------
def _event_form_data():
    """Read and validate the event form. Returns (data, error_message)."""
    data = {
        "title": request.form.get("title", "").strip(),
        "description": request.form.get("description", "").strip(),
        "category": request.form.get("category", "").strip(),
        "venue": request.form.get("venue", "").strip(),
        "event_date": request.form.get("event_date", "").strip(),
        "event_time": request.form.get("event_time", "10:00").strip() or "10:00",
    }
    try:
        data["capacity"] = int(request.form.get("capacity", ""))
        data["price"] = float(request.form.get("price", "0") or 0)
    except ValueError:
        return data, "Capacity must be a whole number and price must be a number."
    if not all([data["title"], data["description"], data["venue"], data["event_date"]]):
        return data, "Please fill in title, description, venue and date."
    if data["category"] not in CATEGORIES:
        return data, "Please choose a valid category."
    if data["capacity"] < 1 or data["price"] < 0:
        return data, "Capacity must be at least 1 and price cannot be negative."
    if data["event_date"] < date.today().isoformat():
        return data, "Event date cannot be in the past."
    return data, None


@app.route("/events/new", methods=["GET", "POST"])
@login_required
def create_event():
    if request.method == "POST":
        data, error = _event_form_data()
        if error:
            flash(error, "error")
            return render_template("event_form.html", event=data, categories=CATEGORIES, mode="Create")
        execute(
            """INSERT INTO events
               (title, description, category, venue, event_date, event_time, capacity, price, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (data["title"], data["description"], data["category"], data["venue"],
             data["event_date"], data["event_time"], data["capacity"], data["price"],
             session["user_id"]),
        )
        flash("Event created successfully.", "success")
        return redirect(url_for("dashboard"))
    return render_template("event_form.html", event={}, categories=CATEGORIES, mode="Create")


@app.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@login_required
def edit_event(event_id):
    event = query_one("SELECT * FROM events WHERE id = ?", (event_id,))
    if not event:
        flash("Event not found.", "error")
        return redirect(url_for("index"))
    if not can_manage(event, current_user()):
        flash("You can only edit events created by you.", "error")
        return redirect(url_for("index"))
    if request.method == "POST":
        data, error = _event_form_data()
        if error:
            flash(error, "error")
            data["id"] = event_id
            return render_template("event_form.html", event=data, categories=CATEGORIES, mode="Edit")
        execute(
            """UPDATE events SET title = ?, description = ?, category = ?, venue = ?,
               event_date = ?, event_time = ?, capacity = ?, price = ? WHERE id = ?""",
            (data["title"], data["description"], data["category"], data["venue"],
             data["event_date"], data["event_time"], data["capacity"], data["price"], event_id),
        )
        flash("Event updated successfully.", "success")
        return redirect(url_for("dashboard"))
    event["event_date"] = str(event["event_date"])
    return render_template("event_form.html", event=event, categories=CATEGORIES, mode="Edit")


@app.route("/events/<int:event_id>/delete", methods=["POST"])
@login_required
def delete_event(event_id):
    event = query_one("SELECT * FROM events WHERE id = ?", (event_id,))
    if not event:
        flash("Event not found.", "error")
    elif not can_manage(event, current_user()):
        flash("You can only delete events created by you.", "error")
    else:
        execute("DELETE FROM bookings WHERE event_id = ?", (event_id,))
        execute("DELETE FROM events WHERE id = ?", (event_id,))
        flash("Event deleted.", "success")
    return redirect(url_for("dashboard"))


# ---------------------------------------------------------------------------
# Bookings
# ---------------------------------------------------------------------------
@app.route("/events/<int:event_id>/book", methods=["POST"])
@login_required
def book_event(event_id):
    event = query_one("SELECT * FROM events WHERE id = ?", (event_id,))
    if not event:
        flash("Event not found.", "error")
        return redirect(url_for("index"))
    try:
        seats = int(request.form.get("seats", "1"))
    except ValueError:
        seats = 0
    if seats < 1:
        flash("Please choose at least 1 seat.", "error")
        return redirect(url_for("index"))
    # Prevent duplicate bookings for the same user + event.
    if query_one("SELECT id FROM bookings WHERE user_id = ? AND event_id = ?",
                 (session["user_id"], event_id)):
        flash("You have already booked this event. See My Bookings.", "error")
        return redirect(url_for("my_bookings"))
    # Capacity check prevents overbooking.
    booked = int(query_one(
        "SELECT COALESCE(SUM(seats), 0) AS c FROM bookings WHERE event_id = ?", (event_id,)
    )["c"] or 0)
    if booked + seats > event["capacity"]:
        flash(f"Not enough seats left. Only {event['capacity'] - booked} seat(s) available.", "error")
        return redirect(url_for("index"))
    execute("INSERT INTO bookings (user_id, event_id, seats) VALUES (?, ?, ?)",
            (session["user_id"], event_id, seats))
    flash(f"Booked {seats} seat(s) for '{event['title']}'. See you there!", "success")
    return redirect(url_for("my_bookings"))


@app.route("/my-bookings")
@login_required
def my_bookings():
    bookings = query_all(
        """SELECT b.id AS booking_id, b.seats, b.booked_at, e.*
           FROM bookings b JOIN events e ON e.id = b.event_id
           WHERE b.user_id = ? ORDER BY e.event_date ASC""",
        (session["user_id"],),
    )
    for booking in bookings:
        booking["event_date"] = str(booking["event_date"])
    return render_template("my_bookings.html", bookings=bookings)


@app.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    booking = query_one("SELECT * FROM bookings WHERE id = ? AND user_id = ?",
                        (booking_id, session["user_id"]))
    if not booking:
        flash("Booking not found.", "error")
    else:
        execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
        flash("Booking cancelled. Your seats have been released.", "success")
    return redirect(url_for("my_bookings"))


init_db()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
