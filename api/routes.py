"""
API Routes
REST endpoints for the HubSpot Deals ETL service.
All routes prefixed /api/v1/
"""

import uuid
import logging
import threading
from datetime import datetime, timezone

from flask import Blueprint, request, jsonify, current_app
from marshmallow import ValidationError

from api.schemas import ScanStartSchema
from services.job_service import JobService, JobStatus
from services.extraction_service import ExtractionService

logger = logging.getLogger(__name__)
api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

job_service = JobService()


def _get_extraction_service() -> ExtractionService:
    config = current_app.config["EXTRACTION_CONFIG"]
    return ExtractionService(config)


# ------------------------------------------------------------------ #
# Health                                                               #
# ------------------------------------------------------------------ #

@api_bp.route("/health", methods=["GET"])
def health():
    """
    Health check endpoint
    ---
    tags:
      - health
    responses:
      200:
        description: Service is healthy
      503:
        description: Service is unhealthy
    """
    try:
        svc = _get_extraction_service()
        return jsonify({
            "status": "healthy",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "service": "hubspot-deals-etl",
            "version": "1.0.0",
            "pipeline": svc.get_pipeline_info(),
        }), 200
    except Exception as exc:
        logger.error(f"Health check failed: {exc}")
        return jsonify({"status": "unhealthy", "error": str(exc)}), 503


# ------------------------------------------------------------------ #
# Scan lifecycle                                                        #
# ------------------------------------------------------------------ #

@api_bp.route("/scan/start", methods=["POST"])
def start_scan():
    """
    Start a new HubSpot deals extraction scan
    ---
    tags:
      - scan
    parameters:
      - in: body
        name: body
        required: true
        schema:
          properties:
            config:
              type: object
              properties:
                scanId:
                  type: string
                  example: my-scan-001
                organizationId:
                  type: string
                  example: "12345678"
                auth:
                  type: object
                  properties:
                    accessToken:
                      type: string
                      example: pat-na1-xxxxxxxx
                filters:
                  type: object
                  properties:
                    include_archived:
                      type: boolean
                      example: false
    responses:
      202:
        description: Scan started successfully
      400:
        description: Validation error
      401:
        description: Invalid HubSpot credentials
      409:
        description: Scan ID already exists
    """
    body = request.get_json(silent=True) or {}
    try:
        data = ScanStartSchema().load(body)
    except ValidationError as err:
        return jsonify({"error": "Validation failed", "details": err.messages}), 400

    cfg = data["config"]
    scan_id = cfg.get("scanId") or str(uuid.uuid4())
    org_id = cfg["organizationId"]
    auth_config = cfg["auth"]
    filters = cfg.get("filters", {})

    # Check for duplicate scan ID
    existing = job_service.get_job(scan_id)
    if existing:
        return jsonify({
            "error": "Conflict",
            "message": f"Scan ID '{scan_id}' already exists.",
            "status": existing["status"],
        }), 409

    # Validate HubSpot credentials before starting
    svc = _get_extraction_service()
    if not svc.validate_credentials(auth_config):
        return jsonify({
            "success": False,
            "scanId": scan_id,
            "error": "Invalid HubSpot access credentials",
            "message": "Credential validation failed. Check your accessToken.",
        }), 401

    # Create job record
    job_service.create_job(
        scan_id=scan_id,
        organization_id=org_id,
        job_type="hubspot_deals",
        config={"filters": filters},
    )

    # Capture app object BEFORE entering thread
    app = current_app._get_current_object()

    def _run():
        with app.app_context():
            try:
                job_service.update_job_status(
                    scan_id,
                    JobStatus.RUNNING,
                    started_at=datetime.now(timezone.utc),
                )
                result = svc.run_extraction(
                    job_id=scan_id,
                    auth_config=auth_config,
                    filters=filters,
                    organization_id=org_id,
                    checkpoint_callback=job_service.save_checkpoint,
                )
                job_service.update_job_status(
                    scan_id,
                    JobStatus.COMPLETED,
                    records_extracted=result.get("records_extracted", 0),
                    completed_at=datetime.now(timezone.utc),
                )
            except Exception as exc:
                logger.error(f"Extraction thread error [{scan_id}]: {exc}")
                job_service.update_job_status(
                    scan_id,
                    JobStatus.FAILED,
                    error_message=str(exc),
                    completed_at=datetime.now(timezone.utc),
                )

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    return jsonify({
        "success": True,
        "scanId": scan_id,
        "status": "running",
        "startTime": datetime.now(timezone.utc).isoformat(),
        "message": "HubSpot deals extraction scan initiated successfully",
    }), 202


@api_bp.route("/scan/<scan_id>/status", methods=["GET"])
def scan_status(scan_id: str):
    """
    Get scan status
    ---
    tags:
      - scan
    parameters:
      - in: path
        name: scan_id
        type: string
        required: true
    responses:
      200:
        description: Scan status returned
      404:
        description: Scan not found
    """
    job = job_service.get_job(scan_id)
    if not job:
        return jsonify({
            "error": "Not Found",
            "message": f"Scan '{scan_id}' not found"
        }), 404

    checkpoint = job_service.get_checkpoint(scan_id)
    return jsonify({
        "scanId": scan_id,
        "status": job["status"],
        "recordsExtracted": job["records_extracted"],
        "startTime": job["started_at"],
        "completedAt": job["completed_at"],
        "errorMessage": job["error_message"],
        "checkpointInfo": checkpoint,
    }), 200


@api_bp.route("/scan/<scan_id>/result", methods=["GET"])
def scan_result(scan_id: str):
    """
    Get extracted deal records
    ---
    tags:
      - scan
    parameters:
      - in: path
        name: scan_id
        type: string
        required: true
      - in: query
        name: page
        type: integer
        default: 1
      - in: query
        name: per_page
        type: integer
        default: 100
    responses:
      200:
        description: Deal records returned
      404:
        description: Scan not found
      409:
        description: Scan not yet completed
    """
    job = job_service.get_job(scan_id)
    if not job:
        return jsonify({
            "error": "Not Found",
            "message": f"Scan '{scan_id}' not found"
        }), 404

    if job["status"] != "completed":
        return jsonify({
            "error": "Conflict",
            "message": f"Scan is '{job['status']}', not completed yet.",
            "status": job["status"],
        }), 409

    page = int(request.args.get("page", 1))
    per_page = min(int(request.args.get("per_page", 100)), 500)

    from services.database_service import DatabaseService
    db_svc = DatabaseService(current_app.config["EXTRACTION_CONFIG"])
    results = db_svc.get_deals(
        organization_id=job["organization_id"],
        page=page,
        per_page=per_page,
    )

    return jsonify({
        "success": True,
        "scanId": scan_id,
        "recordsExtracted": job["records_extracted"],
        "page": page,
        "per_page": per_page,
        "data": results,
    }), 200


@api_bp.route("/scan/<scan_id>/cancel", methods=["POST"])
def cancel_scan(scan_id: str):
    """
    Cancel a running scan
    ---
    tags:
      - scan
    parameters:
      - in: path
        name: scan_id
        type: string
        required: true
    responses:
      200:
        description: Scan cancelled
      400:
        description: Cannot cancel in current state
      404:
        description: Scan not found
    """
    try:
        job = job_service.cancel_job(scan_id)
        if not job:
            return jsonify({
                "error": "Not Found",
                "message": f"Scan '{scan_id}' not found"
            }), 404
        return jsonify({
            "success": True,
            "scanId": scan_id,
            "status": "cancelled",
            "message": "Scan cancelled successfully",
        }), 200
    except ValueError as exc:
        return jsonify({"error": "Bad Request", "message": str(exc)}), 400


@api_bp.route("/scan/<scan_id>/remove", methods=["DELETE"])
def remove_scan(scan_id: str):
    """
    Delete a scan and all its data
    ---
    tags:
      - scan
    parameters:
      - in: path
        name: scan_id
        type: string
        required: true
    responses:
      200:
        description: Scan removed
      404:
        description: Scan not found
    """
    deleted = job_service.delete_job(scan_id)
    if not deleted:
        return jsonify({
            "error": "Not Found",
            "message": f"Scan '{scan_id}' not found"
        }), 404
    return jsonify({
        "success": True,
        "message": f"Scan '{scan_id}' removed"
    }), 200


# ------------------------------------------------------------------ #
# Jobs & Statistics                                                    #
# ------------------------------------------------------------------ #

@api_bp.route("/jobs/jobs", methods=["GET"])
def list_jobs():
    """
    List all extraction jobs
    ---
    tags:
      - jobs
    parameters:
      - in: query
        name: organizationId
        type: string
      - in: query
        name: status
        type: string
      - in: query
        name: page
        type: integer
        default: 1
      - in: query
        name: per_page
        type: integer
        default: 20
    responses:
      200:
        description: Jobs list returned
    """
    org_id = request.args.get("organizationId")
    status = request.args.get("status")
    page = int(request.args.get("page", 1))
    per_page = min(int(request.args.get("per_page", 20)), 100)

    result = job_service.list_jobs(
        organization_id=org_id,
        status=status,
        page=page,
        per_page=per_page,
    )
    return jsonify(result), 200


@api_bp.route("/jobs/statistics", methods=["GET"])
def job_statistics():
    """
    Get job statistics
    ---
    tags:
      - jobs
    responses:
      200:
        description: Statistics returned
    """
    stats = job_service.get_statistics()
    return jsonify(stats), 200


# ------------------------------------------------------------------ #
# Pipeline info                                                         #
# ------------------------------------------------------------------ #

@api_bp.route("/pipeline/info", methods=["GET"])
def pipeline_info():
    """
    Get DLT pipeline info
    ---
    tags:
      - pipeline
    responses:
      200:
        description: Pipeline info returned
    """
    svc = _get_extraction_service()
    return jsonify(svc.get_pipeline_info()), 200