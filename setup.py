#!/usr/bin/env python3
"""Setup script for Oura MCP Server.

Supports both Personal Access Token (PAT) and OAuth 2.0 authentication.
"""

import os
import sys
import subprocess
import shutil
import json
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))


def install_dependencies():
    """Install required dependencies."""
    print("📦 Installing dependencies...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        print("✅ Dependencies installed successfully")
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to install dependencies: {e}")
        return False
    return True


def check_auth_configuration():
    """Check if any authentication method is configured.
    
    Returns:
        Tuple of (auth_method, is_configured) where auth_method is 
        'oauth', 'pat', or None.
    """
    from dotenv import load_dotenv
    load_dotenv()
    
    # Check for OAuth credentials
    client_id = os.getenv("OURA_CLIENT_ID")
    client_secret = os.getenv("OURA_CLIENT_SECRET")
    
    if client_id and client_secret:
        print("✅ OAuth credentials found (OURA_CLIENT_ID, OURA_CLIENT_SECRET)")
        return ("oauth", True)
    
    # Check for Personal Access Token
    token = os.getenv("OURA_API_TOKEN")
    if token:
        print("✅ Personal Access Token found (OURA_API_TOKEN)")
        return ("pat", True)
    
    print("❌ No authentication configured")
    print("   Please configure one of the following in your .env file:")
    print("")
    print("   Option 1 - Personal Access Token (simpler):")
    print("     OURA_API_TOKEN=your_token_here")
    print("     Get your token from: https://cloud.ouraring.com/personal-access-tokens")
    print("")
    print("   Option 2 - OAuth 2.0 (recommended for production):")
    print("     OURA_CLIENT_ID=your_client_id")
    print("     OURA_CLIENT_SECRET=your_client_secret")
    print("     Register at: https://cloud.ouraring.com/oauth/applications")
    
    return (None, False)


def check_oura_token():
    """Check if Oura API token is configured (legacy function for compatibility)."""
    auth_method, is_configured = check_auth_configuration()
    return is_configured


def setup_oauth():
    """Interactive OAuth setup flow."""
    from oura_mcp.oauth_manager import OAuthManager, OAuthTokenError
    
    oauth = OAuthManager()
    
    if not oauth.is_configured:
        print("❌ OAuth not configured. Please set OURA_CLIENT_ID and OURA_CLIENT_SECRET.")
        return False
    
    if oauth.is_authorized():
        print("✅ OAuth already authorized")
        return True
    
    print("\n🔐 Starting OAuth Authorization Flow...")
    print("=" * 50)
    
    try:
        auth_url = oauth.get_authorization_url()
        print(f"\n📋 Please open this URL in your browser:\n")
        print(f"   {auth_url}\n")
        print("After authorizing, you'll be redirected to a callback URL.")
        print("Copy the FULL callback URL (including the ?code=... part)\n")
        
        callback_url = input("Paste the callback URL here: ").strip()
        
        if not callback_url:
            print("❌ No callback URL provided")
            return False
        
        code, state = oauth.extract_code_from_url(callback_url)
        tokens = oauth.exchange_code_for_tokens(code, state)
        
        print("\n✅ OAuth authorization successful!")
        print(f"   Access token obtained (expires in {tokens.get('expires_in', 86400)} seconds)")
        return True
        
    except OAuthTokenError as e:
        print(f"\n❌ OAuth error: {e}")
        return False
    except KeyboardInterrupt:
        print("\n\n⚠️  OAuth setup cancelled")
        return False


def test_oura_connection():
    """Test Oura API connection."""
    print("🔍 Testing Oura API connection...")
    
    try:
        from oura_mcp.oura_client import OuraClient
        
        # Try to create client
        try:
            client = OuraClient()
        except ValueError as e:
            print(f"❌ Cannot create client: {e}")
            return False
        
        if not client.is_authenticated:
            print("❌ No valid authentication available")
            
            # Check if OAuth needs authorization
            if client.oauth_manager.is_configured and not client.oauth_manager.is_authorized():
                print("   OAuth is configured but not authorized.")
                response = input("   Would you like to complete OAuth authorization now? (y/n): ")
                if response.lower() == 'y':
                    if setup_oauth():
                        # Retry with new auth
                        client = OuraClient()
                    else:
                        return False
                else:
                    return False
        
        if client.test_connection():
            auth_method = "OAuth 2.0" if client.auth_method == "oauth" else "Personal Access Token"
            print(f"✅ Oura API connection successful (using {auth_method})")
            return True
        else:
            print("❌ Oura API connection failed")
            return False
            
    except Exception as e:
        print(f"❌ Error testing connection: {e}")
        return False

def get_claude_config_path():
    """Get Claude Desktop config path based on OS."""
    home = Path.home()
    
    if sys.platform == "darwin":  # macOS
        return home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    elif sys.platform == "win32":  # Windows
        return home / "AppData" / "Roaming" / "Claude" / "claude_desktop_config.json"
    else:  # Linux
        return home / ".config" / "Claude" / "claude_desktop_config.json"

def update_claude_config():
    """Update Claude Desktop configuration."""
    config_path = get_claude_config_path()
    server_path = os.path.abspath("server.py")
    
    # Find the correct python path (prefer venv if available)
    python_cmd = sys.executable
    if not python_cmd or python_cmd == sys.executable:
        # Try common locations
        for cmd in ["python3", "python"]:
            try:
                result = subprocess.run(["which", cmd], capture_output=True, text=True)
                if result.returncode == 0:
                    python_cmd = result.stdout.strip()
                    break
            except:
                continue
    
    print(f"📝 Claude config location: {config_path}")
    print(f"📝 Server script: {server_path}")
    print(f"📝 Python command: {python_cmd}")
    
    # Create the config directory if it doesn't exist
    config_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Load existing config or create new one
    if config_path.exists():
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
        except json.JSONDecodeError:
            config = {}
    else:
        config = {}
    
    # Ensure mcpServers exists
    if "mcpServers" not in config:
        config["mcpServers"] = {}
    
    # Add our server with full python path
    config["mcpServers"]["oura"] = {
        "command": python_cmd,
        "args": [server_path]
    }
    
    # Write the updated config
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)
    
    print("✅ Claude Desktop configuration updated")
    print(f"   Added 'oura' server pointing to: {server_path}")
    print(f"   Using python: {python_cmd}")
    print("\n🔄 Please restart Claude Desktop to load the new server")

def main():
    """Main setup function."""
    print("🚀 Setting up Oura MCP Server")
    print("=" * 40)
    
    # Install dependencies
    if not install_dependencies():
        return
    
    print()  # Blank line for readability
    
    # Check authentication configuration
    auth_method, is_configured = check_auth_configuration()
    
    if not is_configured:
        print("\n⚠️  Setup incomplete - please configure authentication first")
        print("   See .env.example for configuration options")
        return
    
    print()  # Blank line for readability
    
    # For OAuth, check if authorization is needed
    if auth_method == "oauth":
        from oura_mcp.oauth_manager import OAuthManager
        oauth = OAuthManager()
        
        if not oauth.is_authorized():
            print("ℹ️  OAuth credentials found but authorization not complete")
            response = input("   Would you like to complete OAuth authorization now? (y/n): ")
            if response.lower() == 'y':
                if not setup_oauth():
                    print("\n⚠️  OAuth setup incomplete")
                    print("   You can complete authorization later via Claude Desktop")
                    print("   using the 'get_oauth_authorization_url' tool")
            else:
                print("   You can complete authorization later via Claude Desktop")
    
    print()  # Blank line for readability
    
    # Test connection
    if not test_oura_connection():
        print("\n⚠️  Connection test failed, but setup will continue")
        print("   You may need to verify your credentials")
    
    print()  # Blank line for readability
    
    # Update Claude config
    try:
        update_claude_config()
    except Exception as e:
        print(f"⚠️  Could not automatically update Claude config: {e}")
        print("\nManual setup required:")
        print("Add this to your Claude Desktop config:")
        print(f"""
{{
  "mcpServers": {{
    "oura": {{
      "command": "python",
      "args": ["{os.path.abspath('server.py')}"]
    }}
  }}
}}
""")
    
    print("\n🎉 Setup complete!")
    print("   Restart Claude Desktop and you should see Oura tools available")
    
    if auth_method == "oauth":
        print("\n💡 OAuth Tips:")
        print("   - Tokens auto-refresh when expired")
        print("   - Use 'get_oura_status' tool to check auth status")
        print("   - Use 'revoke_oauth_tokens' tool to logout")

if __name__ == "__main__":
    main() 