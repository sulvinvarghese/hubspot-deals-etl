"""
HubSpot Deals DLT Data Source
Implements the DLT pipeline resource for extracting deals from HubSpot CRM API v3.
Supports cursor-based pagination and checkpoint/resume functionality.
"""

import dlt
import logging
from typing import Dict, List, Any, Iterator, Optional, Callable
from datetime import datetime, timezone


def create_data_source(
    api_service,
    auth_config: Dict[str, Any],
    filters: Dict[str, Any],
    checkpoint_callback: Optional[Callable] = None,
    resume_from: Optional[Dict[str, Any]] = None,
):
    """
    Create DLT source resources for HubSpot deals extraction.

    Args:
        api_service: HubSpotAPIService instance
        auth_config: Auth config from request body (contains accessToken)
        filters: Extraction filters and options
        checkpoint_callback: Callable(job_id, checkpoint_data) to persist progress
        resume_from: Checkpoint dict from a previously interrupted job

    Returns:
        List of DLT resource generators
    """

    access_token = auth_config.get("accessToken")
    if not access_token:
        raise ValueError("Missing required auth parameter: accessToken")

    # ------------------------------------------------------------------ #
    # Resource 1: Deal property definitions (schema snapshot)             #
    # ------------------------------------------------------------------ #
    @dlt.resource(
        name="deal_properties",
        write_disposition="replace",
        primary_key="name",
    )
    def get_deal_properties() -> Iterator[Dict[str, Any]]:
        """Extract the full property schema for HubSpot deals."""
        logger = logging.getLogger(__name__)
        logger.info("Extracting deal property definitions")

        try:
            data = api_service.get_deal_properties(access_token)
            count = 0
            for prop in data.get("results", []):
                prop.update(
                    {
                        "_extracted_at": datetime.now(timezone.utc).isoformat(),
                        "_scan_id": filters.get("scan_id"),
                        "_tenant_id": filters.get("organization_id"),
                    }
                )
                yield prop
                count += 1

            logger.info(f"Deal properties extraction complete — {count} properties")

        except Exception as exc:
            logger.error(f"Error extracting deal properties: {exc}")
            raise

    # ------------------------------------------------------------------ #
    # Resource 2: Deals (main extraction with pagination + checkpointing) #
    # ------------------------------------------------------------------ #
    @dlt.resource(
        name="deals",
        write_disposition="replace",
        primary_key="id",
    )
    def get_deals() -> Iterator[Dict[str, Any]]:
        """
        Extract all HubSpot deals with:
        - Cursor-based pagination (HubSpot 'after' param)
        - Automatic checkpoint every 10 pages (~1000 records)
        - Resume support from last saved checkpoint
        - Full property flattening for PostgreSQL storage
        """
        logger = logging.getLogger(__name__)
        job_id = filters.get("scan_id", "unknown")

        # ---- Determine start state (fresh or resume) ----
        if resume_from:
            after_cursor: Optional[str] = resume_from.get("cursor")
            page_count: int = resume_from.get("page_number", 0)
            total_records: int = resume_from.get("records_processed", 0)
            logger.info(
                f"Resuming deals extraction — page {page_count + 1}, "
                f"cursor: {after_cursor}, records so far: {total_records}"
            )
        else:
            after_cursor = None
            page_count = 0
            total_records = 0
            logger.info("Starting fresh deals extraction")

        # ---- Optional filters ----
        include_archived: bool = filters.get("include_archived", False)
        custom_properties: List[str] = filters.get("properties", [])
        checkpoint_every: int = filters.get("checkpoint_every_pages", 10)

        # ---- Discover all available properties ----
        try:
            props_data = api_service.get_deal_properties(access_token)
            all_prop_names = [p["name"] for p in props_data.get("results", [])]
        except Exception:
            logger.warning("Could not fetch property list; using defaults")
            all_prop_names = []

        default_props = [
            "dealname", "amount", "dealstage", "pipeline", "closedate",
            "createdate", "hs_lastmodifieddate", "hubspot_owner_id",
            "dealtype", "description", "hs_deal_stage_probability",
            "hs_is_closed", "hs_is_closed_won", "num_associated_contacts",
        ]

        # Combine defaults + custom, filtered to valid names
        requested = list(set(default_props + custom_properties))
        properties_to_fetch = (
            [p for p in requested if p in all_prop_names]
            if all_prop_names
            else requested
        )
        logger.info(f"Extracting {len(properties_to_fetch)} deal properties")

        # ---- Main pagination loop ----
        try:
            while True:
                logger.debug(
                    f"Fetching deals page {page_count + 1} "
                    f"(after={after_cursor})"
                )

                try:
                    data = api_service.get_deals(
                        access_token=access_token,
                        limit=100,
                        after=after_cursor,
                        properties=properties_to_fetch,
                        archived=include_archived,
                    )
                except Exception as fetch_err:
                    logger.error(
                        f"Failed to fetch deals page {page_count + 1}: {fetch_err}"
                    )
                    # Save error checkpoint before re-raising
                    if checkpoint_callback:
                        try:
                            checkpoint_callback(
                                job_id,
                                {
                                    "phase": "deals_error",
                                    "records_processed": total_records,
                                    "cursor": after_cursor,
                                    "page_number": page_count,
                                    "checkpoint_data": {
                                        "error": str(fetch_err),
                                        "error_page": page_count + 1,
                                        "recovery_cursor": after_cursor,
                                    },
                                },
                            )
                        except Exception:
                            pass
                    raise

                deals = data.get("results", [])
                if not deals:
                    logger.info("No more deals to process — extraction complete")
                    break

                # ---- Yield each deal (flattened) ----
                for deal in deals:
                    deal_id = deal.get("id")
                    raw_props = deal.get("properties", {})

                    flattened: Dict[str, Any] = {
                        "id": deal_id,
                        "created_at": deal.get("createdAt"),
                        "updated_at": deal.get("updatedAt"),
                        "archived": deal.get("archived", False),
                        # Flatten all HubSpot properties to top-level columns
                        **raw_props,
                        # ETL metadata
                        "_extracted_at": datetime.now(timezone.utc).isoformat(),
                        "_scan_id": filters.get("scan_id"),
                        "_tenant_id": filters.get("organization_id"),
                        "_page_number": page_count + 1,
                    }

                    yield flattened
                    total_records += 1

                page_count += 1
                logger.debug(
                    f"Page {page_count} done — {len(deals)} deals, "
                    f"{total_records} total"
                )

                # ---- Checkpoint every N pages ----
                next_cursor: Optional[str] = (
                    data.get("paging", {}).get("next", {}).get("after")
                )

                if checkpoint_callback and page_count % checkpoint_every == 0:
                    try:
                        checkpoint_callback(
                            job_id,
                            {
                                "phase": "deals",
                                "records_processed": total_records,
                                "cursor": next_cursor,
                                "page_number": page_count,
                                "batch_size": 100,
                                "checkpoint_data": {
                                    "pages_processed": page_count,
                                    "last_page_deals": len(deals),
                                    "properties_count": len(properties_to_fetch),
                                    "include_archived": include_archived,
                                },
                            },
                        )
                        logger.info(
                            f"Checkpoint saved — page {page_count}, "
                            f"{total_records} total records"
                        )
                    except Exception as ckpt_err:
                        logger.warning(f"Checkpoint save failed: {ckpt_err}")

                # ---- Check for next page ----
                if not next_cursor:
                    logger.info(
                        f"Deals extraction complete — "
                        f"{total_records} deals across {page_count} pages"
                    )
                    # Final checkpoint
                    if checkpoint_callback:
                        try:
                            checkpoint_callback(
                                job_id,
                                {
                                    "phase": "deals_completed",
                                    "records_processed": total_records,
                                    "cursor": None,
                                    "page_number": page_count,
                                    "checkpoint_data": {
                                        "completion_status": "success",
                                        "total_pages": page_count,
                                        "final_total": total_records,
                                        "properties_extracted": len(
                                            properties_to_fetch
                                        ),
                                    },
                                },
                            )
                        except Exception:
                            pass
                    break

                after_cursor = next_cursor

        except Exception as exc:
            logger.error(f"Deals extraction error: {exc}")
            raise

    return [get_deal_properties, get_deals]