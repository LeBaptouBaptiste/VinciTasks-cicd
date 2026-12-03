"""Tests de non-régression des failles détectées par Bandit et Semgrep (TP jour 3, étape 9)."""
import os
import runpy
from pathlib import Path

import flask
import pytest

WSGI = Path(__file__).resolve().parent.parent / "wsgi.py"


# --- Injection SQL dans la recherche (Bandit B608, Semgrep tainted-sql-string) ---


def test_recherche_injection_sql_ne_renvoie_rien(client):
    client.post("/tasks", json={"title": "Tâche confidentielle"})
    client.post("/tasks", json={"title": "Autre tâche"})
    resp = client.get("/tasks/search", query_string={"q": "' OR '1'='1"})
    assert resp.status_code == 200
    assert resp.get_json() == []


def test_recherche_normale_fonctionne_toujours(client):
    client.post("/tasks", json={"title": "Écrire le pipeline"})
    client.post("/tasks", json={"title": "Relire la PR"})
    resp = client.get("/tasks/search", query_string={"q": "pipeline"})
    assert [t["title"] for t in resp.get_json()] == ["Écrire le pipeline"]


def test_recherche_caracteres_joker_traites_litteralement(client):
    client.post("/tasks", json={"title": "Tâche A"})
    resp = client.get("/tasks/search", query_string={"q": "%"})
    assert resp.get_json() == []


# --- Désérialisation YAML non sûre (Bandit B506, Semgrep avoid-pyyaml-load) ---


def test_import_yaml_objet_python_refuse(client, monkeypatch):
    appels = []
    # Espion à la place de os.system : on vérifie qu'aucune commande n'est exécutée
    monkeypatch.setattr(os, "system", lambda cmd: appels.append(cmd) or 0)
    charge = '!!python/object/apply:os.system ["echo vincitasks-compromis"]'
    resp = client.post("/tasks/import", data=charge, content_type="application/x-yaml")
    assert resp.status_code == 400
    assert appels == []


def test_import_yaml_valide_fonctionne_toujours(client):
    resp = client.post(
        "/tasks/import", data="- Tâche importée\n- Autre tâche\n", content_type="application/x-yaml"
    )
    assert resp.status_code == 201
    assert resp.get_json()["imported"] == 2


def test_import_yaml_mal_forme_refuse(client):
    resp = client.post("/tasks/import", data="- [non fermé", content_type="application/x-yaml")
    assert resp.status_code == 400


# --- Serveur de développement (Bandit B104, Semgrep avoid_app_run_with_bad_host) ---


def _parametres_app_run(monkeypatch):
    """Exécute wsgi.py comme script, en interceptant app.run() pour lire ses paramètres."""
    recu = {}
    monkeypatch.setattr(flask.Flask, "run", lambda self, *args, **kwargs: recu.update(kwargs))
    runpy.run_path(str(WSGI), run_name="__main__")
    return recu


def test_serveur_dev_sans_debug(monkeypatch):
    assert _parametres_app_run(monkeypatch).get("debug", False) is False


def test_serveur_dev_pas_sur_toutes_les_interfaces(monkeypatch):
    host = _parametres_app_run(monkeypatch).get("host", "127.0.0.1")
    assert host not in ("0.0.0.0", "::", "")


@pytest.mark.parametrize("valeur", ["1", "true"])
def test_serveur_dev_ignore_flask_debug(monkeypatch, valeur):
    # Même si quelqu'un exporte FLASK_DEBUG, le point d'entrée ne doit pas activer le débogueur
    monkeypatch.setenv("FLASK_DEBUG", valeur)
    assert _parametres_app_run(monkeypatch).get("debug", False) is False
