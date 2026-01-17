"""OAuth 2.0 manager for Oura API authentication.

This module handles the complete OAuth 2.0 flow for Oura:
1. Authorization URL generation
2. Token exchange from authorization code
3. Secure token storage
4. Automatic token refresh
"""

import os
import json
import time
import secrets
import webbrowser
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
from urllib.parse import urlencode, urlparse, parse_qs
import requests
from dotenv import load_dotenv

# Oura OAuth endpoints
OURA_AUTH_URL = "https://cloud.ouraring.com/oauth/authorize"
OURA_TOKEN_URL = "https://api.ouraring.com/oauth/token"

# Default scopes for Oura OAuth
DEFAULT_SCOPES = [
    "personal",
    "daily",
    "heartrate",
    "workout",
    "tag",
    "session",
    "spo2"
]


class OAuthTokenError(Exception):
    """Exception raised for OAuth token errors."""
    pass


class OAuthManager:
    """Manages OAuth 2.0 authentication for the Oura API.
    
    This class handles:
    - Generating authorization URLs with PKCE (if supported)
    - Exchanging authorization codes for tokens
    - Storing tokens securely in a local file
    - Refreshing expired tokens automatically
    
    Oura OAuth tokens expire after 24 hours and must be refreshed using
    the refresh token.
    """
    
    # Default token file location
    DEFAULT_TOKEN_FILE = ".oura_tokens.json"
    
    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        redirect_uri: Optional[str] = None,
        token_file: Optional[str] = None,
        scopes: Optional[list] = None
    ):
        """Initialize the OAuth manager.
        
        Args:
            client_id: Oura OAuth client ID. Falls back to OURA_CLIENT_ID env var.
            client_secret: Oura OAuth client secret. Falls back to OURA_CLIENT_SECRET env var.
            redirect_uri: OAuth redirect URI. Falls back to OURA_REDIRECT_URI env var
                         or defaults to http://localhost:8080/callback
            token_file: Path to store tokens. Defaults to .oura_tokens.json in current dir.
            scopes: List of OAuth scopes to request. Defaults to all available scopes.
        """
        load_dotenv()
        
        self.client_id = client_id or os.getenv("OURA_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("OURA_CLIENT_SECRET")
        self.redirect_uri = redirect_uri or os.getenv("OURA_REDIRECT_URI", "http://localhost:8080/callback")
        self.scopes = scopes or DEFAULT_SCOPES
        
        # Token storage
        self.token_file = Path(token_file or os.getenv("OURA_TOKEN_FILE", self.DEFAULT_TOKEN_FILE))
        self._tokens: Optional[Dict[str, Any]] = None
        
        # State for CSRF protection
        self._state: Optional[str] = None
    
    @property
    def is_configured(self) -> bool:
        """Check if OAuth credentials are configured."""
        return bool(self.client_id and self.client_secret)
    
    def _generate_state(self) -> str:
        """Generate a random state string for CSRF protection."""
        self._state = secrets.token_urlsafe(32)
        return self._state
    
    def get_authorization_url(self, state: Optional[str] = None) -> str:
        """Generate the OAuth authorization URL.
        
        Args:
            state: Optional state parameter for CSRF protection.
                  If not provided, a random state will be generated.
        
        Returns:
            The full authorization URL to redirect the user to.
            
        Raises:
            OAuthTokenError: If OAuth credentials are not configured.
        """
        if not self.is_configured:
            raise OAuthTokenError(
                "OAuth not configured. Please set OURA_CLIENT_ID and OURA_CLIENT_SECRET "
                "environment variables or pass them to OAuthManager."
            )
        
        state = state or self._generate_state()
        
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.scopes),
            "state": state
        }
        
        return f"{OURA_AUTH_URL}?{urlencode(params)}"
    
    def open_authorization_page(self) -> str:
        """Open the authorization page in the default browser.
        
        Returns:
            The state parameter used (for verification when handling callback).
        """
        url = self.get_authorization_url()
        webbrowser.open(url)
        return self._state
    
    def exchange_code_for_tokens(
        self,
        code: str,
        state: Optional[str] = None
    ) -> Dict[str, Any]:
        """Exchange an authorization code for access and refresh tokens.
        
        Args:
            code: The authorization code from the OAuth callback.
            state: The state parameter from the callback (for verification).
            
        Returns:
            Dict containing access_token, refresh_token, expires_in, etc.
            
        Raises:
            OAuthTokenError: If the exchange fails or state doesn't match.
        """
        if not self.is_configured:
            raise OAuthTokenError("OAuth not configured")
        
        # Verify state if provided and we have a stored state
        if state and self._state and state != self._state:
            raise OAuthTokenError(
                "State mismatch - possible CSRF attack. Please restart the authorization flow."
            )
        
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
            "client_id": self.client_id,
            "client_secret": self.client_secret
        }
        
        try:
            response = requests.post(OURA_TOKEN_URL, data=data)
            response.raise_for_status()
            tokens = response.json()
        except requests.exceptions.HTTPError as e:
            error_detail = ""
            try:
                error_detail = e.response.json()
            except:
                error_detail = e.response.text
            raise OAuthTokenError(f"Token exchange failed: {error_detail}") from e
        except requests.exceptions.RequestException as e:
            raise OAuthTokenError(f"Network error during token exchange: {e}") from e
        
        # Add timestamp for expiry calculation
        tokens["obtained_at"] = int(time.time())
        
        # Store tokens
        self._tokens = tokens
        self._save_tokens()
        
        # Clear state after successful exchange
        self._state = None
        
        return tokens
    
    def refresh_access_token(self) -> Dict[str, Any]:
        """Refresh the access token using the refresh token.
        
        Returns:
            Dict containing the new access_token and updated tokens.
            
        Raises:
            OAuthTokenError: If refresh fails or no refresh token is available.
        """
        if not self.is_configured:
            raise OAuthTokenError("OAuth not configured")
        
        tokens = self.get_tokens()
        if not tokens or "refresh_token" not in tokens:
            raise OAuthTokenError(
                "No refresh token available. Please re-authorize the application."
            )
        
        data = {
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": self.client_id,
            "client_secret": self.client_secret
        }
        
        try:
            response = requests.post(OURA_TOKEN_URL, data=data)
            response.raise_for_status()
            new_tokens = response.json()
        except requests.exceptions.HTTPError as e:
            error_detail = ""
            try:
                error_detail = e.response.json()
            except:
                error_detail = e.response.text
            raise OAuthTokenError(f"Token refresh failed: {error_detail}") from e
        except requests.exceptions.RequestException as e:
            raise OAuthTokenError(f"Network error during token refresh: {e}") from e
        
        # Add timestamp
        new_tokens["obtained_at"] = int(time.time())
        
        # Store updated tokens
        self._tokens = new_tokens
        self._save_tokens()
        
        return new_tokens
    
    def get_tokens(self) -> Optional[Dict[str, Any]]:
        """Get the current tokens, loading from file if needed.
        
        Returns:
            Dict containing tokens, or None if no tokens are stored.
        """
        if self._tokens is None:
            self._load_tokens()
        return self._tokens
    
    def get_valid_access_token(self) -> Optional[str]:
        """Get a valid access token, refreshing if expired.
        
        This method handles the token lifecycle:
        1. Returns cached token if still valid
        2. Refreshes token if expired
        3. Returns None if no tokens or refresh fails
        
        Returns:
            A valid access token string, or None if unavailable.
        """
        tokens = self.get_tokens()
        if not tokens:
            return None
        
        # Check if token is expired (with 5-minute buffer)
        obtained_at = tokens.get("obtained_at", 0)
        expires_in = tokens.get("expires_in", 86400)  # Default 24 hours
        expiry_time = obtained_at + expires_in - 300  # 5-minute buffer
        
        if time.time() > expiry_time:
            # Token expired or about to expire, refresh it
            try:
                tokens = self.refresh_access_token()
            except OAuthTokenError:
                return None
        
        return tokens.get("access_token")
    
    def is_authorized(self) -> bool:
        """Check if we have valid OAuth tokens.
        
        Returns:
            True if we have tokens that can be used (or refreshed).
        """
        tokens = self.get_tokens()
        if not tokens:
            return False
        
        # Check if we have at least an access token or refresh token
        return bool(tokens.get("access_token") or tokens.get("refresh_token"))
    
    def clear_tokens(self) -> None:
        """Clear all stored tokens and delete the token file."""
        self._tokens = None
        if self.token_file.exists():
            self.token_file.unlink()
    
    def _save_tokens(self) -> None:
        """Save tokens to the token file."""
        if self._tokens:
            with open(self.token_file, "w") as f:
                json.dump(self._tokens, f, indent=2)
            # Set restrictive permissions (owner read/write only)
            self.token_file.chmod(0o600)
    
    def _load_tokens(self) -> None:
        """Load tokens from the token file."""
        if self.token_file.exists():
            try:
                with open(self.token_file, "r") as f:
                    self._tokens = json.load(f)
            except (json.JSONDecodeError, IOError):
                self._tokens = None
        else:
            self._tokens = None
    
    def extract_code_from_url(self, callback_url: str) -> Tuple[str, Optional[str]]:
        """Extract the authorization code from a callback URL.
        
        Args:
            callback_url: The full callback URL with query parameters.
            
        Returns:
            Tuple of (code, state) extracted from the URL.
            
        Raises:
            OAuthTokenError: If the URL doesn't contain a valid code.
        """
        parsed = urlparse(callback_url)
        params = parse_qs(parsed.query)
        
        if "error" in params:
            error = params["error"][0]
            error_desc = params.get("error_description", ["Unknown error"])[0]
            raise OAuthTokenError(f"OAuth error: {error} - {error_desc}")
        
        if "code" not in params:
            raise OAuthTokenError("No authorization code found in callback URL")
        
        code = params["code"][0]
        state = params.get("state", [None])[0]
        
        return code, state


def get_oauth_manager() -> OAuthManager:
    """Get a configured OAuth manager instance.
    
    Returns:
        OAuthManager instance configured from environment variables.
    """
    return OAuthManager()
