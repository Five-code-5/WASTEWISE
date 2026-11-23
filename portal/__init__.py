import os

from flask import Flask, render_template


def create_app():
    app = Flask(__name__)

    # Change these when the sites go online (set them as environment variables).
    links = {
        "resident": os.environ.get("RESIDENT_URL", "http://127.0.0.1:5003"),
        "partner": os.environ.get("PARTNER_URL", "http://127.0.0.1:5002"),
        "cenro": os.environ.get("CENRO_URL", "http://127.0.0.1:5001"),
    }

    @app.get("/")
    def home():
        return render_template("portal.html", links=links)

    return app