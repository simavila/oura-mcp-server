"""Local OAuth callback server."""

import os
import socket
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional, Tuple
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv


class OAuthCallbackHandler(BaseHTTPRequestHandler):
    """HTTP request handler for OAuth callback."""

    # Class-level storage for callback results
    authorization_code: Optional[str] = None
    state: Optional[str] = None
    error: Optional[str] = None
    error_description: Optional[str] = None

    def log_message(self, format, *args):
        """Suppress default logging."""
        pass

    def do_GET(self):
        """Handle GET request (OAuth callback)."""
        parsed = urlparse(self.path)

        if parsed.path != "/callback":
            self.send_error(404, "Not Found")
            return

        # Parse query parameters
        params = parse_qs(parsed.query)

        # Check for error
        if "error" in params:
            OAuthCallbackHandler.error = params["error"][0]
            OAuthCallbackHandler.error_description = params.get(
                "error_description", ["Unknown error"]
            )[0]
            self._send_error_response()
            return

        # Get authorization code and state
        if "code" not in params:
            OAuthCallbackHandler.error = "missing_code"
            OAuthCallbackHandler.error_description = "No authorization code received"
            self._send_error_response()
            return

        OAuthCallbackHandler.authorization_code = params["code"][0]
        OAuthCallbackHandler.state = params.get("state", [None])[0]

        self._send_success_response()

    def _send_success_response(self):
        """Send success HTML response."""
        html = """<!DOCTYPE html>
<html>
<head>
    <title>Oura Authorization Successful</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            display: flex;
            justify-content: center;
            align-items: center;
            height: 100vh;
            margin: 0;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        }
        .container {
            text-align: center;
            background: white;
            padding: 40px 60px;
            border-radius: 16px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
        }
        .checkmark {
            font-size: 64px;
            margin-bottom: 20px;
        }
        h1 {
            color: #333;
            margin-bottom: 10px;
        }
        p {
            color: #666;
            margin-bottom: 20px;
        }
        .close-note {
            color: #999;
            font-size: 14px;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="checkmark">&#10003;</div>
        <h1>Authorization Successful!</h1>
        <p>Your Oura account has been connected to the MCP server.</p>
        <p class="close-note">You can close this window and return to your terminal.</p>
    </div>
</body>
</html>"""

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", len(html))
        self.end_headers()
        self.wfile.write(html.encode())

    def _send_error_response(self):
        """Send error HTML response."""
        error = OAuthCallbackHandler.error or "Unknown error"
        description = OAuthCallbackHandler.error_description or ""

        html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Oura Authorization Failed</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            display: flex;
            justify-content: center;
            align-items: center;
            height: 100vh;
            margin: 0;
            background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
        }}
        .container {{
            text-align: center;
            background: white;
            padding: 40px 60px;
            border-radius: 16px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
        }}
        .error-icon {{
            font-size: 64px;
            margin-bottom: 20px;
        }}
        h1 {{
            color: #333;
            margin-bottom: 10px;
        }}
        p {{
            color: #666;
            margin-bottom: 20px;
        }}
        .error-details {{
            color: #c0392b;
            font-size: 14px;
            background: #ffeaea;
            padding: 10px 20px;
            border-radius: 8px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="error-icon">&#10007;</div>
        <h1>Authorization Failed</h1>
        <p>There was a problem connecting your Oura account.</p>
        <div class="error-details">
            <strong>Error:</strong> {error}<br>
            {description}
        </div>
        <p>Please close this window and try again.</p>
    </div>
</body>
</html>"""

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", len(html))
        self.end_headers()
        self.wfile.write(html.encode())


def find_available_port(preferred_port: int = 8080) -> int:
    """Find an available port, starting with the preferred port.

    Args:
        preferred_port: Port to try first.

    Returns:
        An available port number.
    """
    # Try preferred port first
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("localhost", preferred_port))
        sock.close()
        return preferred_port
    except OSError:
        pass

    # Find any available port
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("localhost", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def get_oauth_port() -> int:
    """Get the OAuth callback port from environment or find an available one.

    Returns:
        Port number to use for OAuth callback server.
    """
    load_dotenv()
    preferred_port = int(os.getenv("OURA_OAUTH_PORT", "8080"))
    return find_available_port(preferred_port)


def run_callback_server(port: int, timeout: int = 300) -> Tuple[Optional[str], Optional[str]]:
    """Run the OAuth callback server and wait for the callback.

    Args:
        port: Port to listen on.
        timeout: Timeout in seconds.

    Returns:
        Tuple of (authorization_code, state) or (None, None) if failed.
    """
    # Reset class-level state
    OAuthCallbackHandler.authorization_code = None
    OAuthCallbackHandler.state = None
    OAuthCallbackHandler.error = None
    OAuthCallbackHandler.error_description = None

    server = HTTPServer(("localhost", port), OAuthCallbackHandler)
    server.timeout = timeout

    # Wait for one request
    server.handle_request()
    server.server_close()

    if OAuthCallbackHandler.error:
        raise ValueError(
            f"OAuth error: {OAuthCallbackHandler.error} - "
            f"{OAuthCallbackHandler.error_description}"
        )

    return OAuthCallbackHandler.authorization_code, OAuthCallbackHandler.state
