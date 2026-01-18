"""Token manager for OAuth token storage and refresh."""

import json
import os
import stat
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List


class AuthorizationRequired(Exception):
    """Raised when OAuth authorization is needed."""
    pass


@dataclass
class TokenData:
    """OAuth token data."""
    access_token: str
    refresh_token: str
    expires_at: int
    scopes: List[str]
    token_type: str = "Bearer"

    def to_dict(self) -> dict:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "scopes": self.scopes,
            "token_type": self.token_type,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TokenData":
        return cls(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_at=data["expires_at"],
            scopes=data.get("scopes", []),
            token_type=data.get("token_type", "Bearer"),
        )


class TokenManager:
    """Manages OAuth token storage and refresh."""

    DEFAULT_SCOPES = ["daily", "heartrate", "personal", "email"]

    def __init__(self, storage_path: Optional[Path] = None):
        """Initialize the token manager.

        Args:
            storage_path: Custom path for token storage. If not provided,
                         uses platform-appropriate default.
        """
        self.storage_path = storage_path or self._get_default_path()
        self._ensure_storage_dir()

    def _get_default_path(self) -> Path:
        """Get platform-appropriate token storage path."""
        if os.name == "nt":  # Windows
            base = Path(os.environ.get("APPDATA", Path.home()))
        else:  # macOS, Linux
            base = Path.home() / ".config"

        return base / "oura-mcp" / "tokens.json"

    def _ensure_storage_dir(self) -> None:
        """Ensure the storage directory exists with proper permissions."""
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

        # Set directory permissions to 700 (owner only) on Unix
        if os.name != "nt":
            os.chmod(self.storage_path.parent, stat.S_IRWXU)

    def load_tokens(self) -> Optional[TokenData]:
        """Load tokens from storage.

        Returns:
            TokenData if tokens exist and are valid, None otherwise.
        """
        if not self.storage_path.exists():
            return None

        try:
            with open(self.storage_path, "r") as f:
                data = json.load(f)
            return TokenData.from_dict(data)
        except (json.JSONDecodeError, KeyError, TypeError):
            return None

    def save_tokens(self, tokens: TokenData) -> None:
        """Save tokens to storage with secure permissions.

        Args:
            tokens: TokenData to save.
        """
        self._ensure_storage_dir()

        # Write to temp file first, then rename for atomicity
        temp_path = self.storage_path.with_suffix(".tmp")

        with open(temp_path, "w") as f:
            json.dump(tokens.to_dict(), f, indent=2)

        # Set file permissions to 600 (owner read/write only) on Unix
        if os.name != "nt":
            os.chmod(temp_path, stat.S_IRUSR | stat.S_IWUSR)

        # Atomic rename
        temp_path.rename(self.storage_path)

    def clear_tokens(self) -> None:
        """Remove stored tokens."""
        if self.storage_path.exists():
            self.storage_path.unlink()

    def is_token_expired(self, buffer_seconds: int = 0) -> bool:
        """Check if access token is expired.

        Args:
            buffer_seconds: Consider expired if within this many seconds of expiry.

        Returns:
            True if expired or no tokens exist.
        """
        tokens = self.load_tokens()
        if not tokens:
            return True

        return time.time() >= (tokens.expires_at - buffer_seconds)

    def needs_refresh(self, buffer_minutes: int = 5) -> bool:
        """Check if token should be refreshed.

        Args:
            buffer_minutes: Refresh if within this many minutes of expiry.

        Returns:
            True if refresh is needed.
        """
        return self.is_token_expired(buffer_seconds=buffer_minutes * 60)

    def get_access_token(self) -> str:
        """Get the current access token.

        Returns:
            The access token string.

        Raises:
            AuthorizationRequired: If no valid tokens exist.
        """
        tokens = self.load_tokens()
        if not tokens:
            raise AuthorizationRequired(
                "No OAuth tokens found. Run 'python oauth_setup.py' to authorize."
            )
        return tokens.access_token

    def get_refresh_token(self) -> str:
        """Get the current refresh token.

        Returns:
            The refresh token string.

        Raises:
            AuthorizationRequired: If no valid tokens exist.
        """
        tokens = self.load_tokens()
        if not tokens:
            raise AuthorizationRequired(
                "No OAuth tokens found. Run 'python oauth_setup.py' to authorize."
            )
        return tokens.refresh_token

    def get_token_info(self) -> dict:
        """Get information about the current token state.

        Returns:
            Dict with token status information.
        """
        tokens = self.load_tokens()
        if not tokens:
            return {
                "authenticated": False,
                "message": "Not authenticated. Run 'python oauth_setup.py' to authorize."
            }

        expires_in = tokens.expires_at - time.time()
        if expires_in <= 0:
            return {
                "authenticated": False,
                "expired": True,
                "message": "Token expired. Run 'python oauth_setup.py' to re-authorize."
            }

        from datetime import datetime
        expires_at_str = datetime.fromtimestamp(tokens.expires_at).strftime("%Y-%m-%d %H:%M:%S")
        days_remaining = int(expires_in / 86400)

        return {
            "authenticated": True,
            "expires_at": expires_at_str,
            "days_remaining": days_remaining,
            "scopes": tokens.scopes,
        }
