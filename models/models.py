"""
SQLAlchemy Models
Defines Job and JobCheckpoint tables used by the Job Service.
"""

from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, DateTime, Text, JSON
from models.database import db


class Job(db.Model):
    """Tracks the lifecycle of each extraction scan."""

    __tablename__ = "jobs"

    id = Column(String(255), primary_key=True)
    organization_id = Column(String(255), nullable=False, index=True)
    job_type = Column(String(100), nullable=False, default="hubspot_deals")
    status = Column(String(50), nullable=False, default="pending", index=True)
    records_extracted = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    config = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self):
        return f"<Job {self.id} status={self.status}>"


class JobCheckpoint(db.Model):
    """Stores the latest extraction progress for resumable jobs."""

    __tablename__ = "job_checkpoints"

    id = Column(String(255), primary_key=True)
    job_id = Column(String(255), nullable=False, index=True)
    phase = Column(String(100), nullable=True)
    records_processed = Column(Integer, default=0)
    cursor = Column(Text, nullable=True)
    page_number = Column(Integer, default=0)
    batch_size = Column(Integer, default=100)
    checkpoint_data = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self):
        return (
            f"<JobCheckpoint job={self.job_id} "
            f"phase={self.phase} records={self.records_processed}>"
        )