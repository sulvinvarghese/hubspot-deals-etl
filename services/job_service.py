"""
Job Service — Job Lifecycle Management
Handles create, update, query, and cancellation of extraction jobs.
Persists state in PostgreSQL via SQLAlchemy.
"""

import uuid
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from models.models import Job, JobCheckpoint
from models.database import db

logger = logging.getLogger(__name__)


class JobStatus:
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    CRASHED = "crashed"


class JobService:
    """Manages extraction job records and their lifecycle."""

    # ------------------------------------------------------------------ #
    # Job CRUD                                                             #
    # ------------------------------------------------------------------ #

    def create_job(
        self,
        scan_id: str,
        organization_id: str,
        job_type: str = "hubspot_deals",
        config: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """Create a new job record and return its serialised form."""
        try:
            job = Job(
                id=scan_id,
                organization_id=organization_id,
                job_type=job_type,
                status=JobStatus.PENDING,
                config=config or {},
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            db.session.add(job)
            db.session.commit()
            logger.info(f"Job created: {scan_id}")
            return self._serialize(job)
        except Exception as exc:
            db.session.rollback()
            logger.error(f"Failed to create job {scan_id}: {exc}")
            raise

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Return serialised job or None if not found."""
        job = Job.query.get(job_id)
        return self._serialize(job) if job else None

    def list_jobs(
        self,
        organization_id: Optional[str] = None,
        status: Optional[str] = None,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]:
        """List jobs with optional filters and pagination."""
        query = Job.query

        if organization_id:
            query = query.filter_by(organization_id=organization_id)
        if status:
            query = query.filter_by(status=status)

        query = query.order_by(Job.created_at.desc())
        paginated = query.paginate(page=page, per_page=per_page, error_out=False)

        return {
            "jobs": [self._serialize(j) for j in paginated.items],
            "total": paginated.total,
            "page": page,
            "per_page": per_page,
            "pages": paginated.pages,
        }

    def update_job_status(
        self,
        job_id: str,
        status: str,
        records_extracted: int = 0,
        error_message: Optional[str] = None,
        started_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None,
    ) -> Optional[Dict[str, Any]]:
        """Update job status and optional metadata."""
        try:
            job = Job.query.get(job_id)
            if not job:
                logger.warning(f"Job not found for status update: {job_id}")
                return None

            job.status = status
            job.updated_at = datetime.now(timezone.utc)

            if records_extracted:
                job.records_extracted = records_extracted
            if error_message:
                job.error_message = error_message
            if started_at:
                job.started_at = started_at
            if completed_at:
                job.completed_at = completed_at

            db.session.commit()
            logger.info(f"Job {job_id} status → {status}")
            return self._serialize(job)
        except Exception as exc:
            db.session.rollback()
            logger.error(f"Failed to update job {job_id}: {exc}")
            raise

    def cancel_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Cancel a pending or running job."""
        job = Job.query.get(job_id)
        if not job:
            return None

        if job.status not in (JobStatus.PENDING, JobStatus.RUNNING):
            raise ValueError(
                f"Cannot cancel job in state '{job.status}'. "
                "Only pending or running jobs can be cancelled."
            )

        job.status = JobStatus.CANCELLED
        job.updated_at = datetime.now(timezone.utc)
        job.completed_at = datetime.now(timezone.utc)
        db.session.commit()
        logger.info(f"Job {job_id} cancelled")
        return self._serialize(job)

    def delete_job(self, job_id: str) -> bool:
        """Delete a job and all its checkpoints."""
        try:
            job = Job.query.get(job_id)
            if not job:
                return False

            JobCheckpoint.query.filter_by(job_id=job_id).delete()
            db.session.delete(job)
            db.session.commit()
            logger.info(f"Job {job_id} deleted")
            return True
        except Exception as exc:
            db.session.rollback()
            logger.error(f"Failed to delete job {job_id}: {exc}")
            raise

    # ------------------------------------------------------------------ #
    # Checkpoint management                                                #
    # ------------------------------------------------------------------ #

    def save_checkpoint(self, job_id: str, checkpoint_data: Dict[str, Any]):
        """Upsert the latest checkpoint for a job."""
        try:
            existing = JobCheckpoint.query.filter_by(job_id=job_id).first()
            if existing:
                existing.phase = checkpoint_data.get("phase")
                existing.records_processed = checkpoint_data.get("records_processed", 0)
                existing.cursor = checkpoint_data.get("cursor")
                existing.page_number = checkpoint_data.get("page_number", 0)
                existing.batch_size = checkpoint_data.get("batch_size", 100)
                existing.checkpoint_data = checkpoint_data.get("checkpoint_data", {})
                existing.updated_at = datetime.now(timezone.utc)
            else:
                ckpt = JobCheckpoint(
                    id=str(uuid.uuid4()),
                    job_id=job_id,
                    phase=checkpoint_data.get("phase"),
                    records_processed=checkpoint_data.get("records_processed", 0),
                    cursor=checkpoint_data.get("cursor"),
                    page_number=checkpoint_data.get("page_number", 0),
                    batch_size=checkpoint_data.get("batch_size", 100),
                    checkpoint_data=checkpoint_data.get("checkpoint_data", {}),
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                )
                db.session.add(ckpt)

            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            logger.warning(f"Checkpoint save failed for {job_id}: {exc}")

    def get_checkpoint(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Return the latest checkpoint for a job."""
        ckpt = JobCheckpoint.query.filter_by(job_id=job_id).first()
        if not ckpt:
            return None
        return {
            "phase": ckpt.phase,
            "records_processed": ckpt.records_processed,
            "cursor": ckpt.cursor,
            "page_number": ckpt.page_number,
            "batch_size": ckpt.batch_size,
            "checkpoint_data": ckpt.checkpoint_data,
        }

    def get_statistics(self) -> Dict[str, Any]:
        """Aggregate statistics across all jobs."""
        try:
            total = Job.query.count()
            completed = Job.query.filter_by(status=JobStatus.COMPLETED).count()
            failed = Job.query.filter_by(status=JobStatus.FAILED).count()
            running = Job.query.filter_by(status=JobStatus.RUNNING).count()
            cancelled = Job.query.filter_by(status=JobStatus.CANCELLED).count()

            return {
                "total_jobs": total,
                "completed": completed,
                "failed": failed,
                "running": running,
                "cancelled": cancelled,
                "success_rate": round(completed / total * 100, 1) if total else 0,
            }
        except Exception as exc:
            logger.error(f"Statistics query failed: {exc}")
            return {}

    # ------------------------------------------------------------------ #
    # Private helpers                                                      #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _serialize(job: Job) -> Dict[str, Any]:
        return {
            "id": job.id,
            "organization_id": job.organization_id,
            "job_type": job.job_type,
            "status": job.status,
            "records_extracted": job.records_extracted or 0,
            "error_message": job.error_message,
            "config": job.config or {},
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        }