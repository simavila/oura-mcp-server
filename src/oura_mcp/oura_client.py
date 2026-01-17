"""Oura API client for fetching ring data.

Supports two authentication methods:
1. Personal Access Token (PAT) - Simple, static token from Oura Cloud
2. OAuth 2.0 - Dynamic tokens with automatic refresh (recommended)

The client automatically detects which method is configured and uses
the appropriate authentication.
"""

import os
from datetime import datetime, date
from typing import Dict, Any, Optional, List
import requests
from dotenv import load_dotenv

from .oauth_manager import OAuthManager, OAuthTokenError


class OuraClient:
    """Client for interacting with the Oura API.
    
    This client supports two authentication methods:
    
    1. Personal Access Token (PAT):
       - Set OURA_API_TOKEN environment variable
       - Simple and static, good for personal use
       
    2. OAuth 2.0:
       - Set OURA_CLIENT_ID and OURA_CLIENT_SECRET environment variables
       - Tokens auto-refresh, better for production apps
       - Requires initial authorization flow
    
    The client prefers OAuth if configured and authorized, falling back to PAT.
    """
    
    BASE_URL = "https://api.ouraring.com/v2/usercollection"
    
    def __init__(
        self,
        api_token: Optional[str] = None,
        oauth_manager: Optional[OAuthManager] = None,
        prefer_oauth: bool = True
    ):
        """Initialize the Oura client.
        
        Args:
            api_token: Oura API personal access token. If not provided,
                      will try to load from OURA_API_TOKEN environment variable.
            oauth_manager: Optional OAuthManager instance for OAuth authentication.
                          If not provided and OAuth is configured, one will be created.
            prefer_oauth: If True, prefer OAuth over PAT when both are available.
                         Defaults to True.
        """
        load_dotenv()
        
        self._api_token = api_token or os.getenv("OURA_API_TOKEN")
        self._oauth_manager = oauth_manager
        self._prefer_oauth = prefer_oauth
        self._auth_method: Optional[str] = None
        
        # Initialize OAuth manager if not provided
        if self._oauth_manager is None:
            self._oauth_manager = OAuthManager()
        
        # Determine authentication method
        self._initialize_auth()
    
    def _initialize_auth(self) -> None:
        """Determine and initialize the authentication method."""
        # Try OAuth first if preferred and configured
        if self._prefer_oauth and self._oauth_manager.is_configured:
            if self._oauth_manager.is_authorized():
                self._auth_method = "oauth"
                return
        
        # Fall back to PAT
        if self._api_token:
            self._auth_method = "pat"
            return
        
        # Check OAuth as fallback
        if self._oauth_manager.is_configured and self._oauth_manager.is_authorized():
            self._auth_method = "oauth"
            return
        
        # No authentication available
        self._auth_method = None
    
    @property
    def auth_method(self) -> Optional[str]:
        """Get the current authentication method ('oauth', 'pat', or None)."""
        return self._auth_method
    
    @property
    def is_authenticated(self) -> bool:
        """Check if the client has valid authentication."""
        return self._auth_method is not None
    
    @property
    def oauth_manager(self) -> OAuthManager:
        """Get the OAuth manager instance."""
        return self._oauth_manager
    
    def _get_headers(self) -> Dict[str, str]:
        """Get the authorization headers for API requests.
        
        Returns:
            Dict with Authorization header.
            
        Raises:
            ValueError: If no valid authentication is available.
        """
        if self._auth_method == "oauth":
            token = self._oauth_manager.get_valid_access_token()
            if token:
                return {"Authorization": f"Bearer {token}"}
            # Token refresh failed, try to fall back to PAT
            if self._api_token:
                self._auth_method = "pat"
                return {"Authorization": f"Bearer {self._api_token}"}
            raise ValueError(
                "OAuth token expired and could not be refreshed. "
                "Please re-authorize the application."
            )
        
        elif self._auth_method == "pat":
            return {"Authorization": f"Bearer {self._api_token}"}
        
        else:
            raise ValueError(
                "No authentication configured. Please either:\n"
                "1. Set OURA_API_TOKEN for Personal Access Token auth, or\n"
                "2. Set OURA_CLIENT_ID and OURA_CLIENT_SECRET and complete OAuth authorization"
            )
    
    @property
    def headers(self) -> Dict[str, str]:
        """Get authorization headers (for backward compatibility)."""
        return self._get_headers()
    
    def _make_request(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Make a request to the Oura API.
        
        Args:
            endpoint: API endpoint (e.g., "sleep", "activity")
            params: Query parameters
            
        Returns:
            JSON response from the API
            
        Raises:
            ValueError: If the API request fails
        """
        url = f"{self.BASE_URL}/{endpoint}"
        
        try:
            headers = self._get_headers()
            response = requests.get(url, headers=headers, params=params)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                # If using OAuth, try to refresh and retry once
                if self._auth_method == "oauth":
                    try:
                        self._oauth_manager.refresh_access_token()
                        headers = self._get_headers()
                        response = requests.get(url, headers=headers, params=params)
                        response.raise_for_status()
                        return response.json()
                    except (OAuthTokenError, requests.exceptions.HTTPError):
                        pass
                
                auth_hint = (
                    "Please check your Oura API token."
                    if self._auth_method == "pat"
                    else "Please re-authorize the application."
                )
                raise ValueError(f"Authentication failed. {auth_hint}") from e
            elif e.response.status_code == 429:
                raise ValueError(
                    "Rate limit exceeded. Please try again later."
                ) from e
            else:
                raise ValueError(
                    f"API request failed: {e.response.status_code} - {e.response.text}"
                ) from e
        except requests.exceptions.RequestException as e:
            raise ValueError(f"Network error: {str(e)}") from e
    
    def get_auth_status(self) -> Dict[str, Any]:
        """Get detailed authentication status.
        
        Returns:
            Dict with authentication method, status, and additional info.
        """
        status = {
            "authenticated": self.is_authenticated,
            "method": self._auth_method,
            "oauth_configured": self._oauth_manager.is_configured,
            "oauth_authorized": self._oauth_manager.is_authorized() if self._oauth_manager.is_configured else False,
            "pat_configured": bool(self._api_token)
        }
        
        if self._auth_method == "oauth":
            tokens = self._oauth_manager.get_tokens()
            if tokens:
                status["token_expires_in"] = tokens.get("expires_in", "unknown")
                obtained_at = tokens.get("obtained_at", 0)
                if obtained_at:
                    import time
                    age = int(time.time() - obtained_at)
                    status["token_age_seconds"] = age
        
        return status
    
    def test_connection(self) -> bool:
        """Test if the API connection works.
        
        Returns:
            True if connection successful, False otherwise
        """
        if not self.is_authenticated:
            return False
        
        try:
            headers = self._get_headers()
            response = requests.get(
                "https://api.ouraring.com/v2/usercollection/personal_info",
                headers=headers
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