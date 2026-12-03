"""Test de non-régression du DAST (TP jour 4, étape 2).

Les alertes ZAP corrigées (10021, 10038, 10063, 90004, cache) ne doivent pas revenir :
chaque réponse de l'API porte les en-têtes de sécurité, y compris les erreurs.
"""
import pytest

EN_TETES_ATTENDUS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ),
    "Cache-Control": "no-store",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Resource-Policy": "same-origin",
}

# Plusieurs routes et plusieurs cas : succès, création, introuvable (404 de l'API),
# route inconnue (404 HTML de Flask, celle que ZAP a scannée), requête invalide (400)
REQUETES = [
    ("get", "/health", None),
    ("get", "/tasks", None),
    ("post", "/tasks", {"title": "Tâche"}),
    ("get", "/tasks/999", None),
    ("get", "/", None),
    ("get", "/robots.txt", None),
    ("post", "/tasks", {}),
]


@pytest.mark.parametrize("methode, url, corps", REQUETES)
@pytest.mark.parametrize("en_tete, valeur", EN_TETES_ATTENDUS.items())
def test_en_tete_de_securite_present(client, methode, url, corps, en_tete, valeur):
    resp = getattr(client, methode)(url, json=corps)
    assert resp.headers.get(en_tete) == valeur
