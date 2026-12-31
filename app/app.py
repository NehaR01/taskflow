import logging
import os
import sqlite3

from flask import Flask, abort, g, redirect, render_template, request, url_for
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

STATUSES = ["To do", "In progress", "Done"]
REQUESTS = Counter("app_requests_total", "HTTP requests", ["method", "endpoint", "status"])


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DB"] = db_path or os.getenv("DB_PATH", "tasks.db")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DB"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        if "db" in g:
            g.db.close()

    with app.app_context():
        db().execute(
            "CREATE TABLE IF NOT EXISTS tasks ("
            "id INTEGER PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL)"
        )
        db().commit()

    def change(sql, args):
        cursor = db().execute(sql, args)
        db().commit()
        if cursor.rowcount == 0:
            abort(404)
        app.logger.info("%s %s", sql.split()[0], args)
        return redirect(url_for("index"))

    @app.get("/")
    def index():
        tasks = db().execute("SELECT * FROM tasks ORDER BY id").fetchall()
        return render_template("index.html", tasks=tasks, statuses=STATUSES)

    @app.post("/tasks")
    def add():
        title = request.form.get("title", "").strip()
        if not title:
            abort(400, "Enter a task title.")
        return change("INSERT INTO tasks (title, status) VALUES (?, ?)", (title, STATUSES[0]))

    @app.post("/tasks/<int:task_id>/status")
    def update(task_id):
        status = request.form.get("status")
        if status not in STATUSES:
            abort(400, "Unknown status.")
        return change("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))

    @app.post("/tasks/<int:task_id>/delete")
    def delete(task_id):
        return change("DELETE FROM tasks WHERE id = ?", (task_id,))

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
