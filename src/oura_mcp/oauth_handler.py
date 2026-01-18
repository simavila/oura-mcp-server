"""OAuth handler for Oura API authentication."""

import os
import secrets
import time
from typing import List, Optional
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv

from .token_manager import TokenData, TokenManager, AuthorizationRequired


class OAuthHandler:
    """Handles OAuth2 authorization flow for Oura API."""

    AUTHORIZE_URL = "https://cloud.ouraring.com/oauth/authorize"
    TOKEN_URL = "https://api.ouraring.com/oauth/token"
    REVOKE_URL = "https://api.ouraring.com/oauth/revoke"

    DEFAULT_SCOPES = ["daily", "heartrate", "personal", "email"]

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        redirect_uri: Optional[str] = None,
        token_manager: Optional[TokenManager] = None,
    ):
        """Initialize the OAuth handler.

        Args:
            client_id: OAuth client ID. If not provided, reads from OURA_CLIENT_ID.
            client_secret: OAuth client secret. If not provided, reads from OURA_CLIENT_SECRET.
            redirect_uri: OAuth redirect URI. Defaults to http://localhost:8080/callback.
            token_manager: TokenManager instance for storing tokens.
        """
        load_dotenv()

        self.client_id = client_id or os.getenv("OURA_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("OURA_CLIENT_SECRET")

        if not self.client_id or not self.client_secret:
            raise ValueError(
                "OAuth credentials not found. Please set OURA_CLIENT_ID and "
                "OURA_CLIENT_SECRET in your .env file."
            )

        port = os.getenv("OURA_OAUTH_PORT", "8080")
        self.redirect_uri = redirect_uri or f"http://localhost:{port}/callback"

        self.token_manager = token_manager or TokenManager()
        self._state: Optional[str] = None

    def generate_state(self) -> str:
        """Generate a secure state parameter for CSRF protection.

        Returns:
            A random state string.
        """
        self._state = secrets.token_urlsafe(32)
        return self._state

    def get_authorization_url(self, scopes: Optional[List[str]] = None) -> str:
        """Generate the OAuth authorization URL.

        Args:
            scopes: List of scopes to request. Defaults to DEFAULT_SCOPES.

        Returns:
            The full authorization URL.
        """
        if scopes is None:
            scopes = self.DEFAULT_SCOPES

        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(scopes),
            "state": self.generate_state(),
        }

        return f"{self.AUTHORIZE_URL}?{urlencode(params)}"

    def validate_state(self, state: str) -> bool:
        """Validate the state parameter from callback.

        Args:
            state: State parameter from the callback.

        Returns:
            True if state matches, False otherwise.
        """
        return state == self._state

    def exchange_code(self, code: str, scopes: Optional[List[str]] = None) -> TokenData:
        """Exchange authorization code for tokens.

        Args:
            code: Authorization code from the callback.
            scopes: Scopes that were requested.

        Returns:
            TokenData with access and refresh tokens.

        Raises:
            ValueError: If the token exchange fails.
        """
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }

        response = requests.post(self.TOKEN_URL, data=data)

        if response.status_code != 200:
            raise ValueError(f"Token exchange failed: {response.status_code} - {response.text}")

        token_response = response.json()

        tokens = TokenData(
            access_token=token_response["access_token"],
            refresh_token=token_response["refresh_token"],
            expires_at=int(time.time()) + token_response["expires_in"],
            scopes=scopes or self.DEFAULT_SCOPES,
            token_type=token_response.get("token_type", "Bearer"),
        )

        self.token_manager.save_tokens(tokens)
        return tokens

    def refresh_tokens(self, refresh_token: Optional[str] = None) -> TokenData:
        """Refresh access token using refresh token.

        Note: Oura refresh tokens are single-use and invalidated after use.

        Args:
            refresh_token: Refresh token to use. If not provided, loads from storage.

        Returns:
            New TokenData with fresh tokens.

        Raises:
            AuthorizationRequired: If refresh fails (token expired/invalid).
        """
        if refresh_token is None:
            refresh_token = self.token_manager.get_refresh_token()

        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }

        response = requests.post(self.TOKEN_URL, data=data)

        if response.status_code != 200:
            # Refresh failed - token is invalid or expired
            self.token_manager.clear_tokens()
            raise AuthorizationRequired(
                "Token refresh failed. Run 'python oauth_setup.py' to re-authorize."
            )

        token_response = response.json()

        # Get existing scopes from stored tokens
        existing_tokens = self.token_manager.load_tokens()
        scopes = existing_tokens.scopes if existing_tokens else self.DEFAULT_SCOPES

        tokens = TokenData(
            access_token=token_response["access_token"],
            refresh_token=token_response["refresh_token"],
            expires_at=int(time.time()) + token_response["expires_in"],
            scopes=scopes,
            token_type=token_response.get("token_type", "Bearer"),
        )

        # Save new tokens immediately (refresh token is single-use)
        self.token_manager.save_tokens(tokens)
        return tokens

    def ensure_valid_token(self) -> str:
        """Ensure we have a valid access token, refreshing if needed.

        Returns:
            A valid access token.

        Raises:
            AuthorizationRequired: If no valid token available and refresh fails.
        """
        tokens = self.token_manager.load_tokens()

        if not tokens:
            raise AuthorizationRequired(
                "No OAuth tokens found. Run 'python oauth_setup.py' to authorize."
            )

        # Check if token needs refresh (within 5 minutes of expiry)
        if self.token_manager.needs_refresh(buffer_minutes=5):
            tokens = self.refresh_tokens(tokens.refresh_token)

        return tokens.access_token

    def revoke_token(self, access_token: Optional[str] = None) -> bool:
        """Revoke an access token.

        Args:
            access_token: Token to revoke. If not provided, revokes stored token.

        Returns:
            True if revocation succeeded.
        """
        if access_token is None:
            try:
                access_token = self.token_manager.get_access_token()
            except AuthorizationRequired:
                return False

        response = requests.get(f"{self.REVOKE_URL}?access_token={access_token}")

        if response.status_code == 200:
            self.token_manager.clear_tokens()
            return True

        return False
