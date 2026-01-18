# Oura MCP Server

An MCP server that enables Claude Desktop to access and analyze your Oura Ring data.

## Features

- Access sleep data and trends
- View activity metrics
- Check readiness scores
- Custom date range queries
- Connection status checking
- OAuth authentication (recommended) or Personal Access Token

## Prerequisites

- Python 3.10 or higher
- An Oura Ring and active Oura account
- Claude Desktop

## Quick Setup (OAuth - Recommended)

Oura is deprecating Personal Access Tokens. OAuth is the recommended authentication method.

### 1. Clone and Install

```bash
git clone https://github.com/yourusername/oura-mcp-server.git
cd oura-mcp-server
pip install -r requirements.txt
```

### 2. Create an Oura Developer Application

1. Go to [Oura Developer Portal](https://cloud.ouraring.com/oauth/applications)
2. Click "New Application"
3. Fill in:
   - **Name**: Claude Desktop Oura MCP (or any name)
   - **Redirect URI**: `http://localhost:8080/callback`
4. Save and copy your `Client ID` and `Client Secret`

### 3. Configure Credentials

```bash
cp .env.example .env
```

Edit `.env` and add your credentials:
```
OURA_CLIENT_ID=your_client_id_here
OURA_CLIENT_SECRET=your_client_secret_here
```

### 4. Authorize with OAuth

```bash
python oauth_setup.py
```

This will:
- Open your browser to Oura's authorization page
- Ask you to grant permission
- Store the OAuth tokens securely

### 5. Configure Claude Desktop

```bash
python setup.py
```

### 6. Restart Claude Desktop

That's it! You can now ask Claude about your Oura data.

## Legacy Setup (Personal Access Token)

> **Note**: Oura is deprecating Personal Access Tokens. Use OAuth instead.

If you prefer to use a Personal Access Token:

1. Log in to [Oura Cloud](https://cloud.ouraring.com)
2. Go to Account > Personal Access Tokens
3. Create a new token and copy it
4. Add to `.env`:
   ```
   OURA_API_TOKEN=your_token_here
   ```
5. Run `python setup.py` and restart Claude Desktop

## Usage

Once configured, you can ask Claude to analyze your data:

- "How did I sleep last night?"
- "Show me my sleep data for the past week"
- "Analyze my sleep patterns this month"
- "Compare my activity levels between last week and this week"
- "Check my Oura authentication status"

## Re-authorization

If your OAuth token expires or you need to re-authorize:

```bash
python oauth_setup.py --force
```

## Manual Configuration

If the automated setup doesn't work, configure Claude Desktop manually:

### macOS
Edit `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "oura": {
      "command": "python",
      "args": ["/full/path/to/oura-mcp-server/server.py"]
    }
  }
}
```

### Windows
Edit `%APPDATA%\Claude\claude_desktop_config.json` with the same configuration.

## Privacy & Security

- OAuth tokens are stored securely at `~/.config/oura-mcp/tokens.json` (with restricted permissions)
- No health data is cached or stored by this server
- All data is fetched fresh from Oura's API for each request
- The server only logs errors, never personal health information

## Contributing

Contributions are welcome and appreciated.

## License

MIT License - see LICENSE file for details
