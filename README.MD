# Oura MCP Server

An MCP server that enables Claude Desktop to access and analyze your Oura Ring data.

## Background

I tried looking for existing Oura libraries to analyze my data but couldn't find any good options, so I decided to create this MCP server to bridge that gap.

## Features

- Access sleep data and trends
- View activity metrics
- Check readiness scores
- Custom date range queries
- Connection status checking
- **OAuth 2.0 support** with automatic token refresh
- Backward compatible with Personal Access Tokens

## Prerequisites

- Python 3.10 or higher
- An Oura Ring and active Oura account
- Oura API credentials (see Authentication section)
- Claude Desktop

## Authentication

This server supports two authentication methods:

### Option 1: Personal Access Token (PAT) - Simpler

Best for personal use. Tokens don't expire but are static.

1. Log in to [Oura Cloud](https://cloud.ouraring.com)
2. Go to **Account > Personal Access Tokens**
3. Click "Create New Personal Access Token"
4. Copy the token and add to `.env`:

```bash
OURA_API_TOKEN=your_token_here
```

### Option 2: OAuth 2.0 - Recommended for Production

Best for applications or when you want automatic token refresh.

1. Go to [Oura Developer Portal](https://cloud.ouraring.com/oauth/applications)
2. Create a new application
3. Note your Client ID and Client Secret
4. Add to `.env`:

```bash
OURA_CLIENT_ID=your_client_id
OURA_CLIENT_SECRET=your_client_secret
OURA_REDIRECT_URI=http://localhost:8080/callback
```

5. Complete authorization via setup script or Claude Desktop tools

**OAuth Benefits:**
- Tokens auto-refresh (no manual token rotation)
- More secure (tokens expire after 24 hours)
- Standard OAuth 2.0 flow

## Quick Setup

1. Clone this repository:

```bash
git clone https://github.com/yourusername/oura-mcp-server.git
cd oura-mcp-server
```

2. Configure authentication (see Authentication section above):

```bash
cp .env.example .env
# Edit .env with your credentials
```

3. Run the automated setup:

```bash
python setup.py
```

4. Restart Claude Desktop

The setup script will automatically:
- Install all dependencies
- Detect your authentication method
- Guide you through OAuth authorization (if using OAuth)
- Test your Oura API connection
- Configure Claude Desktop

## Manual Setup (if needed)

If the automated setup doesn't work, you can configure manually:

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Configure Claude Desktop

The server script is located at: `/path/to/oura-mcp-server/server.py`

#### macOS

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

#### Windows

Edit `%APPDATA%\Claude\claude_desktop_config.json` with the same configuration.

### OAuth Authorization (Manual)

If using OAuth and you didn't complete authorization during setup:

1. In Claude Desktop, use the `get_oauth_authorization_url` tool
2. Open the URL in your browser and authorize
3. Copy the callback URL you're redirected to
4. Use the `complete_oauth_authorization` tool with the callback URL

## Available Tools

The server provides these tools in Claude Desktop:

### Data Tools
- **get_sleep_data** - Get sleep data for a date range
- **get_activity_data** - Get daily activity data
- **get_readiness_data** - Get readiness scores

### Authentication Tools
- **get_oura_status** - Check authentication status and test connection
- **get_oauth_authorization_url** - Get OAuth authorization URL (OAuth only)
- **complete_oauth_authorization** - Complete OAuth flow with callback URL
- **revoke_oauth_tokens** - Clear OAuth tokens to logout

## Usage

Once configured, you can ask Claude to analyze and plot your data:

- "How did I sleep last night?"
- "Show me my sleep data for the past week"
- "Analyze my sleep patterns this month"
- "Compare my activity levels between last week and this week"
- "Check my Oura connection status"

Claude Desktop is great for running basic analysis and getting quick insights from your Oura data. However, for more advanced statistical analysis, machine learning, or complex data science tasks, I recommend exporting your data as a CSV and using [julius.ai](https://julius.ai) to analyze it. Julius.ai provides powerful data analysis capabilities that can handle more sophisticated analytical workflows.

## Privacy & Security

- Personal Access Tokens are stored locally in your `.env` file
- OAuth tokens are stored in `.oura_tokens.json` with restricted permissions (600)
- No health data is cached or stored by this server
- All data is fetched fresh from Oura's API for each request
- The server only logs errors, never personal health information
- OAuth tokens auto-expire after 24 hours and are refreshed automatically

## Troubleshooting

### OAuth Issues

**"OAuth not configured"**
- Ensure both `OURA_CLIENT_ID` and `OURA_CLIENT_SECRET` are set in `.env`

**"State mismatch" error**
- Start a fresh authorization flow with `get_oauth_authorization_url`

**Token refresh failing**
- Use `revoke_oauth_tokens` and re-authorize

### Connection Issues

**"Authentication failed"**
- Verify your credentials in `.env`
- For PAT: ensure token is valid at cloud.ouraring.com
- For OAuth: try re-authorizing

## Contributing

Contributions are welcome and appreciated.

## License

MIT License - see LICENSE file for details