"""Oura API client for fetching ring data."""

import os
from datetime import datetime, date
from typing import Dict, Any, Optional, List
import requests
from dotenv import load_dotenv

from .token_manager import TokenManager, AuthorizationRequired


class OuraClient:
    """Client for interacting with the Oura API."""

    BASE_URL = "https://api.ouraring.com/v2/usercollection"

    def __init__(
        self,
        api_token: Optional[str] = None,
        token_manager: Optional[TokenManager] = None,
        oauth_handler: Optional["OAuthHandler"] = None,
    ):
        """Initialize the Oura client.

        Args:
            api_token: Oura API personal access token. If not provided,
                      will try OAuth tokens or OURA_API_TOKEN environment variable.
            token_manager: TokenManager for OAuth token storage.
            oauth_handler: OAuthHandler for token refresh.
        """
        self.token_manager = token_manager
        self.oauth_handler = oauth_handler
        self._api_token = api_token
        self._use_oauth = False

        # Priority: 1) Direct token, 2) OAuth, 3) Environment variable
        if api_token:
            self._api_token = api_token
        elif token_manager:
            # Try to use OAuth tokens
            try:
                self._api_token = token_manager.get_access_token()
                self._use_oauth = True
            except AuthorizationRequired:
                # Fall back to environment variable
                self._try_env_token()
        else:
            # Try OAuth first, then fall back to environment variable
            self._try_oauth_then_env()

    def _try_oauth_then_env(self) -> None:
        """Try to use OAuth tokens, falling back to environment variable."""
        # Try OAuth tokens
        tm = TokenManager()
        try:
            self._api_token = tm.get_access_token()
            self.token_manager = tm
            self._use_oauth = True
            return
        except AuthorizationRequired:
            pass

        # Fall back to environment variable
        self._try_env_token()

    def _try_env_token(self) -> None:
        """Try to load token from environment variable."""
        load_dotenv()
        self._api_token = os.getenv("OURA_API_TOKEN")
        if not self._api_token:
            raise AuthorizationRequired(
                "No Oura authentication found. Either:\n"
                "  1. Run 'python oauth_setup.py' to authorize with OAuth, or\n"
                "  2. Set OURA_API_TOKEN in your .env file (deprecated)"
            )

    @property
    def headers(self) -> Dict[str, str]:
        """Get request headers with current token."""
        return {
            "Authorization": f"Bearer {self._api_token}"
        }

    def _refresh_token_if_needed(self) -> None:
        """Refresh the OAuth token if needed."""
        if not self._use_oauth or not self.token_manager:
            return

        if self.token_manager.needs_refresh(buffer_minutes=5):
            # Create OAuth handler if not provided
            if not self.oauth_handler:
                from .oauth_handler import OAuthHandler
                try:
                    self.oauth_handler = OAuthHandler(token_manager=self.token_manager)
                except ValueError:
                    # No OAuth credentials configured
                    return

            try:
                tokens = self.oauth_handler.refresh_tokens()
                self._api_token = tokens.access_token
            except AuthorizationRequired:
                raise

    def _make_request(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        retry_on_401: bool = True,
    ) -> Dict[str, Any]:
        """Make a request to the Oura API.

        Args:
            endpoint: API endpoint (e.g., "sleep", "activity")
            params: Query parameters
            retry_on_401: Whether to retry with refreshed token on 401

        Returns:
            JSON response from the API

        Raises:
            AuthorizationRequired: If authentication fails and cannot be refreshed
            ValueError: If the API request fails for other reasons
        """
        # Refresh token if needed before making request
        self._refresh_token_if_needed()

        url = f"{self.BASE_URL}/{endpoint}"

        try:
            response = requests.get(url, headers=self.headers, params=params)

            # Handle 401 with token refresh
            if response.status_code == 401 and retry_on_401 and self._use_oauth:
                if self.oauth_handler:
                    try:
                        tokens = self.oauth_handler.refresh_tokens()
                        self._api_token = tokens.access_token
                        # Retry the request once
                        return self._make_request(endpoint, params, retry_on_401=False)
                    except AuthorizationRequired:
                        raise
                raise AuthorizationRequired(
                    "Authentication failed. Run 'python oauth_setup.py' to re-authorize."
                )

            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                raise AuthorizationRequired(
                    "Authentication failed. Please check your Oura API token or "
                    "run 'python oauth_setup.py' to re-authorize."
                )
            elif e.response.status_code == 429:
                raise ValueError(
                    "Rate limit exceeded. Please try again later."
                )
            else:
                raise ValueError(
                    f"API request failed: {e.response.status_code} - {e.response.text}"
                )
        except requests.exceptions.RequestException as e:
            raise ValueError(f"Network error: {str(e)}")

    def test_connection(self) -> bool:
        """Test if the API connection works.

        Returns:
            True if connection successful, False otherwise
        """
        try:
            # Refresh token if needed
            self._refresh_token_if_needed()

            # Try to fetch personal info to test the connection
            response = requests.get(
                "https://api.ouraring.com/v2/usercollection/personal_info",
                headers=self.headers
            )
            response.raise_for_status()
            return True
        except Exception:
            return False

    def get_sleep_data(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Fetch sleep data for a date range.

        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            List of sleep sessions
        """
        params = {
            "start_date": start_date,
            "end_date": end_date
        }
        response = self._make_request("sleep", params)
        return response.get("data", [])

    def get_activity_data(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Fetch activity data for a date range.

        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            List of daily activity data
        """
        params = {
            "start_date": start_date,
            "end_date": end_date
        }
        response = self._make_request("daily_activity", params)
        return response.get("data", [])

    def get_readiness_data(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Fetch readiness data for a date range.

        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            List of daily readiness scores
        """
        params = {
            "start_date": start_date,
            "end_date": end_date
        }
        response = self._make_request("daily_readiness", params)
        return response.get("data", [])

    def get_heart_rate_data(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Fetch heart rate data for a date range.

        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            List of heart rate data points
        """
        params = {
            "start_date": start_date,
            "end_date": end_date
        }
        response = self._make_request("heartrate", params)
        return response.get("data", [])
