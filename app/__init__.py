"""VinciTasks : API de gestion de tâches (fil rouge du module CI/CD M1)."""
from flask import Flask

from app.config import Config
from app.db import init_db
from app.routes import bp

# En-têtes de sécurité ajoutés à chaque réponse (alertes ZAP du jour 4)
EN_TETES_SECURITE = {
    # 10021 : interdit au navigateur de deviner le type MIME (JSON lu comme HTML/script)
    "X-Content-Type-Options": "nosniff",
    # 10038 : l'API ne sert aucun contenu actif ; aucune ressource, aucun cadre autorisés.
    # 10055 : frame-ancestors, base-uri et form-action n'héritent pas de default-src,
    # ils doivent être déclarés explicitement
    "Content-Security-Policy": (
        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ),
    # Données de tâches : jamais conservées par un cache (navigateur ou proxy partagé)
    "Cache-Control": "no-store",
    # 10063 : aucune API sensible du navigateur n'est nécessaire
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # 90004 : les réponses ne sont lisibles que par la même origine
    "Cross-Origin-Resource-Policy": "same-origin",
}


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    init_db(app)
    app.register_blueprint(bp)

    @app.after_request
    def ajouter_en_tetes_securite(response):
        # after_request s'applique aussi aux erreurs 404/405 générées par Flask
        response.headers.update(EN_TETES_SECURITE)
        return response

    return app
