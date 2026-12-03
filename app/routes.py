import yaml
from flask import Blueprint, current_app, jsonify, request

from app.db import get_db

bp = Blueprint("api", __name__)


PRIORITIES = ("basse", "normale", "haute")
DEFAULT_PRIORITY = "normale"


def _to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "done": bool(row["done"]),
        "priority": row["priority"],
    }


@bp.get("/health")
def health():
    return jsonify(status="ok", version=current_app.config["APP_VERSION"])


@bp.get("/tasks")
def list_tasks():
    rows = get_db().execute("SELECT * FROM tasks ORDER BY id").fetchall()
    return jsonify([_to_dict(r) for r in rows])


@bp.post("/tasks")
def create_task():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    if not title:
        return jsonify(error="Le champ 'title' est obligatoire"), 400
    priority = data.get("priority", DEFAULT_PRIORITY)
    if priority not in PRIORITIES:
        return jsonify(error=f"Le champ 'priority' doit valoir {', '.join(PRIORITIES)}"), 400
    db = get_db()
    cur = db.execute(
        "INSERT INTO tasks (title, priority) VALUES (?, ?)", (title, priority)
    )
    db.commit()
    row = db.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(_to_dict(row)), 201


@bp.get("/tasks/<int:task_id>")
def get_task(task_id):
    row = get_db().execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        return jsonify(error="Tâche introuvable"), 404
    return jsonify(_to_dict(row))


@bp.post("/tasks/<int:task_id>/done")
def complete_task(task_id):
    db = get_db()
    cur = db.execute("UPDATE tasks SET done = 1 WHERE id = ?", (task_id,))
    db.commit()
    if cur.rowcount == 0:
        return jsonify(error="Tâche introuvable"), 404
    return get_task(task_id)


@bp.get("/tasks/search")
def search_tasks():
    q = request.args.get("q", "")
    # Requête paramétrée : q est une donnée, jamais du SQL.
    # % et _ sont échappés pour être cherchés littéralement et non comme jokers LIKE.
    motif = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = get_db().execute(
        "SELECT * FROM tasks WHERE title LIKE ? ESCAPE '\\' ORDER BY id", (motif,)
    ).fetchall()
    return jsonify([_to_dict(r) for r in rows])


@bp.post("/tasks/import")
def import_tasks():
    """Importe une liste de tâches au format YAML."""
    try:
        # safe_load ne construit que des types simples (listes, chaînes, nombres…) :
        # les balises !!python/... sont rejetées au lieu d'exécuter du code
        data = yaml.safe_load(request.get_data(as_text=True))
    except yaml.YAMLError:
        return jsonify(error="Document YAML invalide"), 400
    if data is None:
        data = []
    if not isinstance(data, list):
        return jsonify(error="Le document YAML doit être une liste de titres"), 400
    db = get_db()
    for item in data:
        db.execute("INSERT INTO tasks (title) VALUES (?)", (str(item),))
    db.commit()
    return jsonify(imported=len(data)), 201
