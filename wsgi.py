from app import create_app

app = create_app()

if __name__ == "__main__":
    # Serveur de développement uniquement : en local, sans débogueur interactif.
    # En conteneur, l'application est servie par gunicorn (voir le Dockerfile).
    app.run(host="127.0.0.1", port=8000, debug=False)
