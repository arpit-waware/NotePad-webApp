import os
import sqlite3
import time
from datetime import timedelta
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash


# --------------------------------------------------
# 1. PROJECT PATHS
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "database" / "notes.db"


# --------------------------------------------------
# 2. FLASK CONFIGURATION
# --------------------------------------------------

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
    static_url_path="/static",
)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    "change-this-development-secret-key",
)

# Session expires after 15 minutes of inactivity.
SESSION_TIMEOUT = 15 * 60

app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(
    seconds=SESSION_TIMEOUT
)
app.config["SESSION_REFRESH_EACH_REQUEST"] = True
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("COOKIE_SECURE", "false").lower() == "true"
)

# CSRF protection applies to forms and API requests.
csrf = CSRFProtect(app)


# --------------------------------------------------
# 3. DATABASE CONNECTION
# --------------------------------------------------

def get_db():
    """Open and return a SQLite database connection."""
    DATABASE.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


def init_db():
    """Create database tables and apply the user_id migration."""
    conn = get_db()

    try:
        # Create users table.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)

        # Create notes table for new databases.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                user_id INTEGER REFERENCES users(id)
            )
        """)

        # Add user_id to an older notes table if it is missing.
        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(notes)"
            ).fetchall()
        }

        if "user_id" not in columns:
            conn.execute("""
                ALTER TABLE notes
                ADD COLUMN user_id INTEGER REFERENCES users(id)
            """)

        # Create the development account only if its email is not present.
        conn.execute("""
            INSERT OR IGNORE INTO users (username, email, password)
            VALUES (?, ?, ?)
        """, (
            "Arpithere",
            "arpit@notepad.local",
            generate_password_hash("Arpit@123"),
        ))

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# --------------------------------------------------
# 4. LOGIN PROTECTION
# --------------------------------------------------

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({
                    "error": "Please log in to continue."
                }), 401

            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


# --------------------------------------------------
# 5. AUTOMATIC SESSION EXPIRATION
# --------------------------------------------------

@app.before_request
def check_session():
    if "user_id" not in session:
        return None

    current_time = time.time()
    last_seen = session.get("last_seen", current_time)

    if current_time - last_seen > SESSION_TIMEOUT:
        session.clear()

        if request.path.startswith("/api/"):
            return jsonify({
                "error": "Your session has expired. Please log in again."
            }), 401

        flash("Your session expired. Please log in again.", "error")
        return redirect(url_for("login"))

    # Refresh the inactivity timer for an active session.
    session["last_seen"] = current_time
    session.permanent = True

    return None


# Return a JSON error for CSRF failures on API endpoints.
@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    if request.path.startswith("/api/"):
        return jsonify({
            "error": "Security token missing or invalid. Refresh the page and try again."
        }), 400

    return "Security token missing or invalid. Please go back, refresh the page, and try again.", 400


# --------------------------------------------------
# 6. REGISTRATION
# --------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not email or not password:
            flash("All fields are required.", "error")
            return redirect(url_for("register"))

        if len(username) > 50 or len(email) > 254:
            flash("Please use a shorter username or email.", "error")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return redirect(url_for("register"))

        if len(password) > 128:
            flash("Password is too long.", "error")
            return redirect(url_for("register"))

        conn = get_db()

        try:
            conn.execute("""
                INSERT INTO users (username, email, password)
                VALUES (?, ?, ?)
            """, (
                username,
                email,
                generate_password_hash(password),
            ))
            conn.commit()

            flash("Account created successfully. Please log in.", "success")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            conn.rollback()
            flash("This email is already registered.", "error")

        finally:
            conn.close()

    return render_template("register.html")


# --------------------------------------------------
# 7. LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("home"))

    if request.method == "POST":
        login_id = request.form.get("login_id", "").strip()
        password = request.form.get("password", "")

        conn = get_db()

        try:
            user = conn.execute("""
                SELECT *
                FROM users
                WHERE username = ? OR email = ?
            """, (
                login_id,
                login_id.lower(),
            )).fetchone()

        finally:
            conn.close()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["last_seen"] = time.time()

            return redirect(url_for("home"))

        flash("Invalid username/email or password.", "error")

    return render_template("login.html")


# --------------------------------------------------
# 8. LOGOUT
# --------------------------------------------------

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out successfully.", "success")
    return redirect(url_for("login"))


# --------------------------------------------------
# 9. NOTES DASHBOARD
# --------------------------------------------------

@app.route("/")
@login_required
def home():
    return render_template(
        "index.html",
        username=session.get("username"),
    )


# --------------------------------------------------
# 10. GET THE LOGGED-IN USER'S NOTES
# --------------------------------------------------

@app.route("/api/notes", methods=["GET"])
@login_required
def get_notes():
    conn = get_db()

    try:
        notes = conn.execute("""
            SELECT id, title, content, created_at
            FROM notes
            WHERE user_id = ?
            ORDER BY id DESC
        """, (session["user_id"],)).fetchall()

        return jsonify([dict(note) for note in notes])

    finally:
        conn.close()


# --------------------------------------------------
# 11. SAVE A NOTE
# --------------------------------------------------

@app.route("/api/notes", methods=["POST"])
@login_required
def save_note():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request."}), 400

    title = data.get("title", "")
    content = data.get("content", "")

    if not isinstance(title, str) or not isinstance(content, str):
        return jsonify({"error": "Title and content must be text."}), 400

    title = title.strip()
    content = content.strip()

    if not title or not content:
        return jsonify({
            "error": "Title and content are required."
        }), 400

    if len(title) > 150 or len(content) > 20000:
        return jsonify({"error": "Note is too long."}), 400

    conn = get_db()

    try:
        cursor = conn.execute("""
            INSERT INTO notes (title, content, user_id)
            VALUES (?, ?, ?)
        """, (
            title,
            content,
            session["user_id"],
        ))

        conn.commit()

        note = conn.execute("""
            SELECT id, title, content, created_at
            FROM notes
            WHERE id = ?
        """, (cursor.lastrowid,)).fetchone()

        return jsonify(dict(note)), 201

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# --------------------------------------------------
# 12. DELETE A NOTE
# --------------------------------------------------

@app.route("/api/notes/<int:note_id>", methods=["DELETE"])
@login_required
def delete_note(note_id):
    conn = get_db()

    try:
        cursor = conn.execute("""
            DELETE FROM notes
            WHERE id = ? AND user_id = ?
        """, (
            note_id,
            session["user_id"],
        ))

        conn.commit()
        deleted = cursor.rowcount

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

    if deleted == 0:
        return jsonify({"error": "Note not found."}), 404

    return jsonify({
        "message": "Note deleted successfully."
    })


# --------------------------------------------------
# 13. START THE APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    init_db()

    print("Notes App is running!")
    print("Session timeout: 15 minutes")
    print("Open http://127.0.0.1:5000 in your browser.")

    app.run(debug=True)
