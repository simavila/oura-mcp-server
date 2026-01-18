#!/usr/bin/env python3
"""OAuth setup CLI for Oura MCP server.

This script handles the OAuth authorization flow:
1. Starts a local callback server
2. Opens the browser to Oura's authorization page
3. Captures the authorization code
4. Exchanges it for access and refresh tokens
5. Stores the tokens securely

Usage:
    python oauth_setup.py [--force]

Options:
    --force     Force re-authorization even if valid tokens exist
"""

import argparse
import os
import sys
import webbrowser

# Add the src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from oura_mcp.oauth_handler import OAuthHandler
from oura_mcp.oauth_server import get_oauth_port, run_callback_server
from oura_mcp.token_manager import TokenManager


def print_banner():
    """Print the setup banner."""
    print()
    print("=" * 60)
    print("         Oura MCP Server - OAuth Setup")
    print("=" * 60)
    print()


def check_credentials():
    """Check if OAuth credentials are configured."""
    from dotenv import load_dotenv
    load_dotenv()

    client_id = os.getenv("OURA_CLIENT_ID")
    client_secret = os.getenv("OURA_CLIENT_SECRET")

    if not client_id or not client_secret:
        print("ERROR: OAuth credentials not configured.")
        print()
        print("Please add the following to your .env file:")
        print()
        print("    OURA_CLIENT_ID=your_client_id_here")
        print("    OURA_CLIENT_SECRET=your_client_secret_here")
        print()
        print("You can get these from the Oura Developer Portal:")
        print("    https://cloud.ouraring.com/oauth/applications")
        print()
        return False

    return True


def check_existing_tokens(force: bool = False) -> bool:
    """Check if valid tokens already exist.

    Args:
        force: If True, ignore existing tokens.

    Returns:
        True if should proceed with authorization.
    """
    if force:
        return True

    token_manager = TokenManager()
    info = token_manager.get_token_info()

    if info.get("authenticated"):
        print("You are already authenticated!")
        print()
        print(f"  Token expires: {info.get('expires_at')}")
        print(f"  Days remaining: {info.get('days_remaining')}")
        print(f"  Scopes: {', '.join(info.get('scopes', []))}")
        print()
        print("To re-authorize, run: python oauth_setup.py --force")
        print()
        return False

    return True


def run_oauth_flow():
    """Run the OAuth authorization flow."""
    # Get available port
    port = get_oauth_port()
    redirect_uri = f"http://localhost:{port}/callback"

    print(f"Using callback URL: {redirect_uri}")
    print()
    print("IMPORTANT: Make sure this URL is whitelisted in your Oura app settings!")
    print("           https://cloud.ouraring.com/oauth/applications")
    print()

    # Create OAuth handler with custom redirect URI for the port we're using
    try:
        oauth_handler = OAuthHandler(redirect_uri=redirect_uri)
    except ValueError as e:
        print(f"ERROR: {e}")
        return False

    # Generate authorization URL
    auth_url = oauth_handler.get_authorization_url()

    print("Opening browser for authorization...")
    print()
    print("If the browser doesn't open, visit this URL manually:")
    print()
    print(f"    {auth_url}")
    print()

    # Open browser
    webbrowser.open(auth_url)

    print("Waiting for authorization (timeout: 5 minutes)...")
    print()

    # Start callback server and wait for callback
    try:
        code, state = run_callback_server(port, timeout=300)
    except ValueError as e:
        print(f"ERROR: {e}")
        return False
    except KeyboardInterrupt:
        print()
        print("Authorization cancelled.")
        return False

    if not code:
        print("ERROR: No authorization code received.")
        return False

    # Validate state
    if not oauth_handler.validate_state(state):
        print("ERROR: State validation failed. Possible CSRF attack.")
        return False

    print("Authorization code received!")
    print("Exchanging for access token...")
    print()

    # Exchange code for tokens
    try:
        tokens = oauth_handler.exchange_code(code)
    except ValueError as e:
        print(f"ERROR: {e}")
        return False

    print("=" * 60)
    print("         Authorization Successful!")
    print("=" * 60)
    print()
    print("Your Oura account has been connected to the MCP server.")
    print()
    print("Token details:")
    print(f"  Scopes: {', '.join(tokens.scopes)}")

    from datetime import datetime
    expires_at = datetime.fromtimestamp(tokens.expires_at)
    print(f"  Expires: {expires_at.strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    print(f"Tokens saved to: {oauth_handler.token_manager.storage_path}")
    print()
    print("You can now use the Oura MCP server with Claude Desktop.")
    print("Run 'python setup.py' to configure Claude Desktop if you haven't already.")
    print()

    return True


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Set up OAuth authorization for the Oura MCP server."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-authorization even if valid tokens exist",
    )
    args = parser.parse_args()

    print_banner()

    # Check credentials
    if not check_credentials():
        sys.exit(1)

    # Check existing tokens
    if not check_existing_tokens(force=args.force):
        sys.exit(0)

    # Run OAuth flow
    if run_oauth_flow():
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
