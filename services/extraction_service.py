"""
Extraction Service — Main Orchestration Layer
Coordinates the full HubSpot deals extraction pipeline:
  API Service → DLT Data Source → PostgreSQL (via DLT)
"""

import dlt
import logging
import os
import threading
from typing import Dict, Any, Optional, Callable

from .hubspot_api_service import HubSpotAPIService
from .data_source import create_data_source


logger = logging.getLogger(__name__)


class ExtractionService:
    """
    Orchestrates the HubSpot deals DLT extraction pipeline.
    Called by the Job Service to run or resume an extraction job.
    """

    def __init__(self, config: Dict[str, Any], source_type: str = "hubspot_deals"):
        self.config = config
        self.source_type = source_type
        self.api_service = HubSpotAPIService(
            base_url=config.get(
                "hubspot_api_base_url", "https://api.hubapi.com"
            )
        )
        self.pipeline_name = config.get(
            "pipeline_name", "hubspot_deals_etl"
        )
        self.working_dir = config.get("working_dir", ".dlt")
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def validate_credentials(self, auth_config: Dict[str, Any]) -> bool:
        """Validate HubSpot access token before starting extraction."""
        access_token = auth_config.get("accessToken", "")
        return self.api_service.validate_credentials(access_token)

    def run_extraction(
        self,
        job_id: str,
        auth_config: Dict[str, Any],
        filters: Dict[str, Any],
        organization_id: str,
        checkpoint_callback: Optional[Callable] = None,
        resume_from: Optional[Dict[str, Any]] = None,
        progress_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Execute the full DLT extraction pipeline.

        Args:
            job_id: Unique scan/job identifier
            auth_config: HubSpot access token dict
            filters: Extraction options (properties, archived, etc.)
            organization_id: HubSpot portal ID (used as tenant ID)
            checkpoint_callback: Persist checkpoint data
            resume_from: Resume checkpoint dict
            progress_callback: Emit live progress updates

        Returns:
            Result dict with records_extracted, status, etc.
        """
        logger.info(
            f"[{job_id}] Starting {self.source_type} extraction "
            f"for org={organization_id}"
        )

        # Inject job metadata into filters
        filters = {
            **filters,
            "scan_id": job_id,
            "organization_id": organization_id,
        }

        try:
            # Set DLT PostgreSQL credentials from config
            self._configure_dlt_env()

            # Build dataset name (tenant-isolated schema)
            dataset_name = self._build_dataset_name(organization_id)
            logger.info(
                f"[{job_id}] Using DLT dataset/schema: {dataset_name}"
            )

            # Create DLT pipeline
            pipeline = dlt.pipeline(
                pipeline_name=self.pipeline_name,
                destination="postgres",
                dataset_name=dataset_name,
                dev_mode=False,
            )

            # Create data source resources
            resources = create_data_source(
                api_service=self.api_service,
                auth_config=auth_config,
                filters=filters,
                checkpoint_callback=checkpoint_callback,
                resume_from=resume_from,
            )

            # Run the pipeline
            logger.info(f"[{job_id}] Running DLT pipeline")
            load_info = pipeline.run(resources)

            # Parse result
            records_extracted = self._count_records(load_info)
            logger.info(
                f"[{job_id}] Extraction complete — "
                f"{records_extracted} records loaded"
            )

            return {
                "status": "completed",
                "job_id": job_id,
                "records_extracted": records_extracted,
                "dataset_name": dataset_name,
                "load_info": str(load_info),
            }

        except Exception as exc:
            logger.error(
                f"[{job_id}] Extraction failed: {exc}", exc_info=True
            )
            raise

    def get_pipeline_info(self) -> Dict[str, Any]:
        """Return metadata about the DLT pipeline configuration."""
        return {
            "pipeline_name": self.pipeline_name,
            "destination_type": "postgres",
            "source_type": self.source_type,
            "is_active": True,
            "working_dir": self.working_dir,
        }

    # ------------------------------------------------------------------ #
    # Private helpers                                                      #
    # ------------------------------------------------------------------ #

    def _configure_dlt_env(self):
        """Set DLT PostgreSQL destination environment variables."""
        db_cfg = {
            "DESTINATION__POSTGRES__CREDENTIALS__DATABASE": self.config.get(
                "db_name", "hubspot_deals_data"
            ),
            "DESTINATION__POSTGRES__CREDENTIALS__USERNAME": self.config.get(
                "db_user", "postgres"
            ),
            "DESTINATION__POSTGRES__CREDENTIALS__PASSWORD": self.config.get(
                "db_password", ""
            ),
            "DESTINATION__POSTGRES__CREDENTIALS__HOST": self.config.get(
                "db_host", "localhost"
            ),
            "DESTINATION__POSTGRES__CREDENTIALS__PORT": str(
                self.config.get("db_port", 5432)
            ),
        }
        os.environ.update(db_cfg)

    @staticmethod
    def _build_dataset_name(organization_id: str) -> str:
        """
        Build a PostgreSQL-safe schema name for tenant isolation.
        e.g. org '12345' → 'hubspot_deals_12345'
        """
        safe = "".join(c if c.isalnum() else "_" for c in str(organization_id))
        return f"hubspot_deals_{safe}"

    @staticmethod
    def _count_records(load_info) -> int:
        """Extract total loaded record count from DLT LoadInfo."""
        try:
            total = 0
            for package in load_info.load_packages:
                for job in package.jobs.get("completed_jobs", []):
                    if hasattr(job, "row_counts"):
                        total += sum(job.row_counts.values())
            return total
        except Exception:
            return 0