"""
Flask Application Entry Point
Creates and configures the Flask app with Swagger UI documentation.
"""

import logging
import os
from flask import Flask, jsonify
from flask_cors import CORS
from flasgger import Swagger

from config import get_config
from models.database import init_db
from api.routes import api_bp


def create_app(config_name: str = None) -> Flask:
    """Application factory."""
    app = Flask(__name__)

    # Load config
    cfg = get_config(config_name)
    app.config["SECRET_KEY"] = cfg.SECRET_KEY
    app.config["DEBUG"] = cfg.DEBUG
    app.config["SQLALCHEMY_DATABASE_URI"] = cfg.get_database_url()
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_size": cfg.DB_POOL_SIZE,
        "max_overflow": cfg.DB_MAX_OVERFLOW,
        "pool_timeout": cfg.DB_POOL_TIMEOUT,
        "pool_recycle": cfg.DB_POOL_RECYCLE,
        "pool_pre_ping": True,
    }
    app.config["EXTRACTION_CONFIG"] = cfg.get_extraction_config()

    # Logging
    log_level = getattr(logging, cfg.LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # CORS
    CORS(app, resources={r"/api/*": {"origins": cfg.CORS_ORIGINS}})

    # Database
    init_db(app)

    # Swagger / Flasgger
    swagger_config = {
        "headers": [],
        "specs": [
            {
                "endpoint": "apispec",
                "route": "/apispec.json",
                "rule_filter": lambda rule: True,
                "model_filter": lambda tag: True,
            }
        ],
        "static_url_path": "/flasgger_static",
        "swagger_ui": True,
        "specs_route": "/docs/",
    }

    swagger_template = {
        "swagger": "2.0",
        "info": {
            "title": "HubSpot Deals ETL API",
            "description": (
                "REST API for extracting HubSpot CRM deals into PostgreSQL "
                "using DLT pipelines. Supports pagination, checkpointing, "
                "and multi-tenant data isolation."
            ),
            "version": "1.0.0",
        },
        "host": f"localhost:{cfg.PORT}",
        "basePath": "/",
        "schemes": ["http", "https"],
        "consumes": ["application/json"],
        "produces": ["application/json"],
        "tags": [
            {"name": "health", "description": "Health and readiness"},
            {"name": "scan", "description": "Extraction scan lifecycle"},
            {"name": "jobs", "description": "Job management and statistics"},
            {"name": "pipeline", "description": "DLT pipeline information"},
        ],
    }

    Swagger(app, config=swagger_config, template=swagger_template)

    # Register blueprints
    app.register_blueprint(api_bp)

    # Root health shortcut
    @app.route("/health")
    def root_health():
        return jsonify({
            "status": "healthy",
            "service": "hubspot-deals-etl"
        }), 200

    return app


if __name__ == "__main__":
    env = os.environ.get("FLASK_ENV", "development")
    app = create_app(env)
    port = int(os.environ.get("PORT", 5200))
    app.run(host="0.0.0.0", port=port, debug=app.config["DEBUG"])