"""Локальный HTTP API анализа CSI и обращений."""

import os

from flask import Flask, jsonify, render_template
from flask_cors import CORS

from csi.routes import api as csi_api
from inquiries.routes import api as inquiries_api
from jobs import api as jobs_api

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
CORS(app, resources={r"/api/*": {"origins": [r"http://(localhost|127\.0\.0\.1)(:\d+)?$"]}})
app.register_blueprint(csi_api)
app.register_blueprint(inquiries_api)
app.register_blueprint(jobs_api)


@app.get("/")
@app.get("/csi")
@app.get("/csi.html")
def csi_page():
    return render_template("csi.html")


@app.errorhandler(ValueError)
def bad_request(exc):
    return jsonify(success=False, error=str(exc)), 400


@app.errorhandler(FileNotFoundError)
def missing_data(exc):
    return jsonify(success=False, error=str(exc)), 404


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT") or 5002), threaded=True, load_dotenv=False)
