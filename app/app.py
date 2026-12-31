import csv, io, logging, os, secrets, sqlite3
from datetime import date
from functools import wraps

from flask import Flask, Response, abort, flash, g, redirect, render_template, request, session, url_for
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from werkzeug.security import check_password_hash, generate_password_hash

STATUSES = ["To do", "In progress", "Done"]
PRIORITIES = ["High", "Medium", "Low"]
CATEGORIES = ["Work", "Study", "Personal", "Shopping", "Other"]
SORTS = {
    "due": "due = '', due",
    "priority": "CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END",
    "newest": "id DESC",
}
REQUESTS = Counter("app_requests_total", "HTTP requests", ["method", "endpoint", "status"])
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, title TEXT NOT NULL,
  notes TEXT, category TEXT, priority TEXT, status TEXT, due TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""


def create_app(db_path=None):
    app = Flask(__name__)
    path = db_path or os.getenv("DB_PATH", "tasks.db")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("INSERT OR IGNORE INTO settings VALUES ('secret', ?)", (secrets.token_hex(32),))
    admin_password = os.getenv("ADMIN_PASSWORD")
    if admin_password:
        con.execute("INSERT INTO users (name, password) VALUES ('admin', ?) "
                    "ON CONFLICT(name) DO UPDATE SET password = excluded.password",
                    (generate_password_hash(admin_password),))
    con.commit()
    app.secret_key = con.execute("SELECT value FROM settings WHERE key='secret'").fetchone()[0]
    con.close()

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(path)
            g.db.row_factory = sqlite3.Row
        return g.db

    def write(sql, args):
        cursor = db().execute(sql, args)
        db().commit()
        return cursor

    @app.teardown_appcontext
    def close(_error):
        if "db" in g:
            g.db.close()

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    @app.before_request
    def check_csrf():
        session.setdefault("csrf", secrets.token_hex(16))
        if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
            abort(400, "Page expired. Refresh and try again.")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            name = request.form.get("name", "").strip().lower()
            password = request.form.get("password", "")
            user = db().execute("SELECT * FROM users WHERE name = ?", (name,)).fetchone()
            user_id = None
            if request.form.get("action") == "register":
                if user or name == "admin" or not name or len(password) < 6:
                    flash("Choose an unused username and a password of 6 or more characters.")
                else:
                    user_id = write("INSERT INTO users (name, password) VALUES (?, ?)",
                                    (name, generate_password_hash(password))).lastrowid
            elif user and (name != "admin" or admin_password) and check_password_hash(user["password"], password):
                user_id = user["id"]
            else:
                flash("Wrong username or password.")
            if user_id:
                session.clear()
                session.update(user_id=user_id, name=name)
                return redirect(url_for("admin" if name == "admin" else "index"))
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    def form_values():
        f = request.form
        values = [f.get("title", "").strip(), f.get("notes", "").strip(), f.get("category"),
                  f.get("priority"), f.get("status"), f.get("due", "")]
        if (not values[0] or values[2] not in CATEGORIES or values[3] not in PRIORITIES
                or values[4] not in STATUSES):
            abort(400, "Check the task details.")
        if values[5]:
            try:
                date.fromisoformat(values[5])
            except ValueError:
                abort(400, "Enter a valid date.")
        return values

    def my_task(task_id):
        task = db().execute("SELECT * FROM items WHERE id = ? AND user_id = ?",
                            (task_id, session["user_id"])).fetchone()
        return task or abort(404)

    @app.get("/admin")
    @login_required
    def admin():
        if not admin_password or session.get("name") != "admin":
            abort(403)
        users = db().execute(
            "SELECT u.name, COUNT(i.id) AS total, COALESCE(SUM(i.status = 'Done'), 0) AS done "
            "FROM users u LEFT JOIN items i ON i.user_id = u.id "
            "WHERE u.name != 'admin' GROUP BY u.id ORDER BY total DESC").fetchall()
        groups = {field: db().execute(
            f"SELECT {field} AS label, COUNT(*) AS n FROM items GROUP BY {field} ORDER BY n DESC").fetchall()
            for field in ("status", "priority", "category")}
        return render_template("admin.html", users=users, groups=groups,
                               total=sum(u["total"] for u in users), done=sum(u["done"] for u in users))

    @app.get("/")
    @login_required
    def index():
        every = db().execute("SELECT * FROM items WHERE user_id = ?", (session["user_id"],)).fetchall()
        sql, args = "SELECT * FROM items WHERE user_id = ?", [session["user_id"]]
        q = request.args.get("q", "").strip()
        if q:
            sql += " AND (title LIKE ? OR notes LIKE ?)"
            args += [f"%{q}%"] * 2
        for field in ("status", "priority", "category"):
            if request.args.get(field):
                sql += f" AND {field} = ?"
                args.append(request.args[field])
        sql += " ORDER BY " + SORTS.get(request.args.get("sort"), SORTS["due"])
        today = date.today().isoformat()
        stats = {s: sum(t["status"] == s for t in every) for s in STATUSES}
        stats["Overdue"] = sum(bool(t["due"]) and t["due"] < today and t["status"] != "Done" for t in every)
        return render_template("index.html", tasks=db().execute(sql, args).fetchall(), stats=stats,
                               total=len(every), today=today)

    @app.post("/tasks")
    @login_required
    def add():
        write("INSERT INTO items (title, notes, category, priority, status, due, user_id) "
              "VALUES (?, ?, ?, ?, ?, ?, ?)", form_values() + [session["user_id"]])
        app.logger.info("task added by user %s", session["user_id"])
        return redirect(url_for("index"))

    @app.route("/tasks/<int:task_id>", methods=["GET", "POST"])
    @login_required
    def edit(task_id):
        task = my_task(task_id)
        if request.method == "POST":
            write("UPDATE items SET title=?, notes=?, category=?, priority=?, status=?, due=? WHERE id=?",
                  form_values() + [task_id])
            return redirect(url_for("index"))
        return render_template("edit.html", task=task)

    @app.post("/tasks/<int:task_id>/<action>")
    @login_required
    def act(task_id, action):
        my_task(task_id)
        if action == "done":
            write("UPDATE items SET status = 'Done' WHERE id = ?", (task_id,))
        elif action == "delete":
            write("DELETE FROM items WHERE id = ?", (task_id,))
        else:
            abort(404)
        return redirect(url_for("index"))

    @app.get("/export")
    @login_required
    def export():
        out = io.StringIO()
        writer = csv.writer(out)
        fields = ["title", "notes", "category", "priority", "status", "due"]
        writer.writerow(fields)
        for t in db().execute("SELECT * FROM items WHERE user_id = ?", (session["user_id"],)):
            # A leading quote stops spreadsheets running text as a formula
            writer.writerow(["'" + v if v.startswith(("=", "+", "-", "@")) else v
                             for v in (t[f] or "" for f in fields)])
        return Response(out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=tasks.csv"})

    @app.context_processor
    def choices():
        return {"STATUSES": STATUSES, "PRIORITIES": PRIORITIES, "CATEGORIES": CATEGORIES}

    @app.get("/health")
    def health():
        db().execute("SELECT 1")
        return {"status": "ok"}

    @app.get("/metrics")
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    @app.after_request
    def count(response):
        REQUESTS.labels(request.method, request.endpoint or "unknown", response.status_code).inc()
        return response

    return app
