"""
HubSpot Deals API Service
Handles all interactions with the HubSpot CRM API v3 for deals extraction.
Rate limit: 150 requests per 10 seconds (HubSpot standard tier)
"""

import requests
import logging
import time
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone


class HubSpotAPIService:
    """
    Service for interacting with HubSpot CRM API v3 for deals extraction.
    
    Authentication: Private App Access Tokens (Bearer token)
    Base URL: https://api.hubapi.com
    Rate Limit: 150 requests / 10 seconds
    """

    DEALS_ENDPOINT = "/crm/v3/objects/deals"
    PROPERTIES_ENDPOINT = "/crm/v3/properties/deals"
    ACCOUNT_ENDPOINT = "/account-info/v3/details"

    # Default deal properties to extract
    DEFAULT_PROPERTIES = [
        "dealname",
        "amount",
        "dealstage",
        "pipeline",
        "closedate",
        "createdate",
        "hs_lastmodifieddate",
        "hubspot_owner_id",
        "dealtype",
        "description",
        "hs_deal_stage_probability",
        "hs_is_closed",
        "hs_is_closed_won",
        "num_associated_contacts",
    ]

    def __init__(self, base_url: str = "https://api.hubapi.com"):
        self.base_url = base_url.rstrip("/")
        self.logger = logging.getLogger(__name__)
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "HubSpot-Deals-ETL-Service/1.0",
        })
        # Rate limiting tracker
        self._request_count = 0
        self._window_start = time.time()

    def _handle_rate_limit(self):
        """
        Enforce HubSpot rate limit: 150 requests per 10 seconds.
        Uses a sliding window approach with automatic sleep.
        """
        self._request_count += 1
        elapsed = time.time() - self._window_start

        if elapsed < 10 and self._request_count >= 140:
            sleep_time = 10 - elapsed + 0.5
            self.logger.warning(
                f"Approaching rate limit ({self._request_count} requests). "
                f"Sleeping {sleep_time:.1f}s"
            )
            time.sleep(sleep_time)
            self._request_count = 0
            self._window_start = time.time()
        elif elapsed >= 10:
            self._request_count = 1
            self._window_start = time.time()

    def _make_request(self, method: str, url: str, **kwargs) -> requests.Response:
        """
        Make an API request with automatic rate limit and retry handling.
        Retries up to 3 times on 429 (rate limit) or 5xx errors.
        """
        max_retries = 3
        retry_delay = 1

        for attempt in range(max_retries):
            self._handle_rate_limit()
            try:
                response = self.session.request(method, url, timeout=30, **kwargs)

                if response.status_code == 429:
                    retry_after = int(
                        response.headers.get(
                            "X-HubSpot-RateLimit-Interval-Milliseconds", 10000
                        )
                    ) / 1000
                    self.logger.warning(
                        f"Rate limited (429). Retrying after {retry_after:.1f}s "
                        f"(attempt {attempt + 1}/{max_retries})"
                    )
                    time.sleep(retry_after)
                    continue

                if response.status_code >= 500:
                    self.logger.warning(
                        f"Server error {response.status_code}. "
                        f"Retrying in {retry_delay}s (attempt {attempt + 1}/{max_retries})"
                    )
                    time.sleep(retry_delay)
                    retry_delay *= 2
                    continue

                return response

            except requests.exceptions.Timeout:
                self.logger.warning(f"Request timeout (attempt {attempt + 1}/{max_retries})")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    retry_delay *= 2
            except requests.exceptions.ConnectionError as e:
                self.logger.error(f"Connection error: {e}")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    retry_delay *= 2

        raise Exception(f"Request failed after {max_retries} attempts: {method} {url}")

    def set_access_token(self, access_token: str):
        """Set Bearer token for all subsequent requests."""
        self.session.headers.update({"Authorization": f"Bearer {access_token}"})
        self.logger.debug("Access token configured")

    def validate_credentials(self, access_token: str) -> bool:
        """
        Validate HubSpot access token by calling the account info endpoint.
        Returns True if valid, False otherwise.
        """
        try:
            self.logger.info("Validating HubSpot access credentials...")
            self.set_access_token(access_token)

            url = f"{self.base_url}{self.ACCOUNT_ENDPOINT}"
            response = self._make_request("GET", url)

            if response.status_code == 200:
                data = response.json()
                portal_id = data.get("portalId", "unknown")
                self.logger.info(
                    f"Credentials valid. HubSpot Portal ID: {portal_id}"
                )
                return True

            self.logger.error(
                f"Credential validation failed. Status: {response.status_code}, "
                f"Body: {response.text[:200]}"
            )
            return False

        except Exception as e:
            self.logger.error(f"Credential validation error: {e}")
            return False

    def get_account_info(self, access_token: str) -> Optional[Dict[str, Any]]:
        """Retrieve HubSpot portal/account information."""
        try:
            self.set_access_token(access_token)
            url = f"{self.base_url}{self.ACCOUNT_ENDPOINT}"
            response = self._make_request("GET", url)

            if response.status_code == 200:
                return response.json()
            self.logger.warning(f"Account info unavailable: {response.status_code}")
            return None

        except Exception as e:
            self.logger.warning(f"Could not fetch account info: {e}")
            return None

    def get_deal_properties(self, access_token: str) -> Dict[str, Any]:
        """
        Get all available deal property definitions from HubSpot.
        Used to discover available fields before extraction.
        """
        self.set_access_token(access_token)
        url = f"{self.base_url}{self.PROPERTIES_ENDPOINT}"

        self.logger.debug("Fetching deal properties schema")
        response = self._make_request("GET", url)
        response.raise_for_status()

        data = response.json()
        prop_count = len(data.get("results", []))
        self.logger.info(f"Retrieved {prop_count} deal property definitions")
        return data

    def get_deals(
        self,
        access_token: str,
        limit: int = 100,
        after: Optional[str] = None,
        properties: Optional[List[str]] = None,
        archived: bool = False,
    ) -> Dict[str, Any]:
        """
        Fetch a page of deals from HubSpot CRM API.

        Args:
            access_token: HubSpot Private App token
            limit: Records per page (max 100)
            after: Pagination cursor from previous response
            properties: List of property names to include
            archived: Include archived deals

        Returns:
            Dict with 'results' list and optional 'paging' cursor
        """
        self.set_access_token(access_token)

        props = properties or self.DEFAULT_PROPERTIES
        url = f"{self.base_url}{self.DEALS_ENDPOINT}"

        params: Dict[str, Any] = {
            "limit": min(limit, 100),
            "properties": ",".join(props),
            "archived": str(archived).lower(),
        }

        if after:
            params["after"] = after

        self.logger.debug(
            f"Fetching deals: limit={limit}, after={after}, archived={archived}"
        )

        response = self._make_request("GET", url, params=params)
        response.raise_for_status()

        data = response.json()
        result_count = len(data.get("results", []))
        next_cursor = (
            data.get("paging", {}).get("next", {}).get("after")
        )

        self.logger.debug(
            f"Retrieved {result_count} deals. "
            f"Next cursor: {'present' if next_cursor else 'none'}"
        )
        return data

    def get_api_usage(self, access_token: str) -> Optional[Dict[str, Any]]:
        """
        Return current API rate-limit headers from a lightweight call.
        Useful for monitoring before heavy extraction runs.
        """
        try:
            self.set_access_token(access_token)
            url = f"{self.base_url}{self.PROPERTIES_ENDPOINT}"
            response = self._make_request("GET", url, params={"limit": 1})

            if response.status_code == 200:
                usage = {}
                for header in [
                    "X-HubSpot-RateLimit-Daily",
                    "X-HubSpot-RateLimit-Daily-Remaining",
                    "X-HubSpot-RateLimit-Max",
                    "X-HubSpot-RateLimit-Remaining",
                    "X-HubSpot-RateLimit-Interval-Milliseconds",
                ]:
                    if header in response.headers:
                        usage[header] = response.headers[header]

                if usage:
                    usage["timestamp"] = datetime.now(timezone.utc).isoformat()
                    return usage

            return None

        except Exception as e:
            self.logger.debug(f"Could not fetch API usage: {e}")
            return None