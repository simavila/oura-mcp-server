#!/usr/bin/env python3
"""MCP server for Oura Ring data access on Claude Desktop.

Supports two authentication methods:
1. Personal Access Token (PAT) - Set OURA_API_TOKEN in .env
2. OAuth 2.0 - Set OURA_CLIENT_ID and OURA_CLIENT_SECRET in .env
"""

import asyncio
import os
import sys
from typing import Any, Dict, List, Optional

# Add the src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server import NotificationOptions, Server
import mcp.server.stdio

from oura_mcp.oura_client import OuraClient
from oura_mcp.oauth_manager import OAuthManager, OAuthTokenError

server = Server("oura-mcp-server")

# Global instances
oura_client: Optional[OuraClient] = None
oauth_manager: Optional[OAuthManager] = None


def get_oauth_manager() -> OAuthManager:
    """Get or create the OAuth manager."""
    global oauth_manager
    if oauth_manager is None:
        oauth_manager = OAuthManager()
    return oauth_manager


def get_client() -> OuraClient:
    """Get or create the Oura client.
    
    The client will use OAuth if configured and authorized,
    otherwise falls back to Personal Access Token.
    """
    global oura_client
    if oura_client is None:
        try:
            oura_client = OuraClient(oauth_manager=get_oauth_manager())
        except ValueError:
            # No auth configured yet, create client anyway for OAuth flow
            oura_client = OuraClient.__new__(OuraClient)
            oura_client._api_token = None
            oura_client._oauth_manager = get_oauth_manager()
            oura_client._prefer_oauth = True
            oura_client._auth_method = None
    return oura_client


def reset_client() -> None:
    """Reset the client to pick up new authentication."""
    global oura_client
    oura_client = None

def format_sleep_summary(sleep_data: List[Dict[str, Any]]) -> str:
    """Format sleep data into a readable summary."""
    if not sleep_data:
        return "No sleep data found for the specified date range."
    
    summaries = []
    for session in sleep_data:
        day = session.get('day', 'Unknown date')
        total_sleep = session.get('total_sleep_duration', 0) / 3600
        rem_sleep = session.get('rem_sleep_duration', 0) / 3600
        deep_sleep = session.get('deep_sleep_duration', 0) / 3600
        light_sleep = session.get('light_sleep_duration', 0) / 3600
        efficiency = session.get('sleep_efficiency', 0)
        
        summary = f"""
Date: {day}
Total Sleep: {total_sleep:.1f} hours
Sleep Efficiency: {efficiency}%
Sleep Stages:
  - REM: {rem_sleep:.1f} hours
  - Deep: {deep_sleep:.1f} hours
  - Light: {light_sleep:.1f} hours
"""
        summaries.append(summary)
    
    return "\n---\n".join(summaries)

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    """List available tools."""
    return [
        types.Tool(
            name="get_oura_status",
            description="Check Oura authentication status and test connection. Shows whether OAuth or Personal Access Token is being used.",
            inputSchema={
                "type": "object",
                "properties": {},
                "additionalProperties": False
            },
        ),
        types.Tool(
            name="get_oauth_authorization_url",
            description="Get the OAuth authorization URL for Oura. Use this to start the OAuth flow when OURA_CLIENT_ID and OURA_CLIENT_SECRET are configured.",
            inputSchema={
                "type": "object",
                "properties": {},
                "additionalProperties": False
            },
        ),
        types.Tool(
            name="complete_oauth_authorization",
            description="Complete OAuth authorization by providing the callback URL or authorization code from Oura.",
            inputSchema={
                "type": "object",
                "properties": {
                    "callback_url": {
                        "type": "string",
                        "description": "The full callback URL from Oura after authorization (e.g., http://localhost:8080/callback?code=...&state=...)"
                    },
                    "code": {
                        "type": "string",
                        "description": "The authorization code from the callback URL (alternative to providing full URL)"
                    }
                },
                "additionalProperties": False
            },
        ),
        types.Tool(
            name="revoke_oauth_tokens",
            description="Clear stored OAuth tokens. Use this to logout or reset OAuth authentication.",
            inputSchema={
                "type": "object",
                "properties": {},
                "additionalProperties": False
            },
        ),
        types.Tool(
            name="get_sleep_data",
            description="Get sleep data from Oura for a date range",
            inputSchema={
                "type": "object",
                "properties": {
                    "start_date": {
                        "type": "string",
                        "description": "Start date in YYYY-MM-DD format"
                    },
                    "end_date": {
                        "type": "string",
                        "description": "End date in YYYY-MM-DD format"
                    }
                },
                "required": ["start_date", "end_date"],
                "additionalProperties": False
            },
        ),
        types.Tool(
            name="get_activity_data",
            description="Get daily activity data from Oura",
            inputSchema={
                "type": "object",
                "properties": {
                    "start_date": {
                        "type": "string",
                        "description": "Start date in YYYY-MM-DD format"
                    },
                    "end_date": {
                        "type": "string",
                        "description": "End date in YYYY-MM-DD format"
                    }
                },
                "required": ["start_date", "end_date"],
                "additionalProperties": False
            },
        ),
        types.Tool(
            name="get_readiness_data",
            description="Get readiness scores from Oura",
            inputSchema={
                "type": "object",
                "properties": {
                    "start_date": {
                        "type": "string",
                        "description": "Start date in YYYY-MM-DD format"
                    },
                    "end_date": {
                        "type": "string",
                        "description": "End date in YYYY-MM-DD format"
                    }
                },
                "required": ["start_date", "end_date"],
                "additionalProperties": False
            },
        ),
    ]

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict | None) -> list[types.TextContent]:
    """Handle tool calls."""
    if arguments is None:
        arguments = {}

    try:
        # OAuth tools that don't require a fully authenticated client
        if name == "get_oauth_authorization_url":
            oauth = get_oauth_manager()
            if not oauth.is_configured:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ OAuth not configured.\n\n"
                             "To use OAuth, set these environment variables in your .env file:\n"
                             "- OURA_CLIENT_ID=your_client_id\n"
                             "- OURA_CLIENT_SECRET=your_client_secret\n\n"
                             "You can get these from the Oura Developer Portal:\n"
                             "https://cloud.ouraring.com/oauth/applications"
                    )
                ]
            
            try:
                auth_url = oauth.get_authorization_url()
                return [
                    types.TextContent(
                        type="text",
                        text=f"🔗 OAuth Authorization URL:\n\n{auth_url}\n\n"
                             "Please open this URL in your browser and authorize the application.\n"
                             "After authorization, you'll be redirected to a callback URL.\n"
                             "Copy that full URL and use the 'complete_oauth_authorization' tool."
                    )
                ]
            except OAuthTokenError as e:
                return [
                    types.TextContent(
                        type="text",
                        text=f"❌ Error generating authorization URL: {str(e)}"
                    )
                ]
        
        elif name == "complete_oauth_authorization":
            oauth = get_oauth_manager()
            if not oauth.is_configured:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ OAuth not configured. Please set OURA_CLIENT_ID and OURA_CLIENT_SECRET first."
                    )
                ]
            
            callback_url = arguments.get("callback_url")
            code = arguments.get("code")
            
            if not callback_url and not code:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ Please provide either 'callback_url' (the full redirect URL) or 'code' (the authorization code)."
                    )
                ]
            
            try:
                if callback_url:
                    code, state = oauth.extract_code_from_url(callback_url)
                    tokens = oauth.exchange_code_for_tokens(code, state)
                else:
                    tokens = oauth.exchange_code_for_tokens(code)
                
                # Reset client to pick up new auth
                reset_client()
                
                return [
                    types.TextContent(
                        type="text",
                        text="✅ OAuth authorization successful!\n\n"
                             f"Access token obtained (expires in {tokens.get('expires_in', 86400)} seconds).\n"
                             "You can now use all Oura data tools."
                    )
                ]
            except OAuthTokenError as e:
                return [
                    types.TextContent(
                        type="text",
                        text=f"❌ Authorization failed: {str(e)}"
                    )
                ]
        
        elif name == "revoke_oauth_tokens":
            oauth = get_oauth_manager()
            oauth.clear_tokens()
            reset_client()
            return [
                types.TextContent(
                    type="text",
                    text="✅ OAuth tokens cleared. You'll need to re-authorize to use OAuth again."
                )
            ]
        
        # Get client for remaining tools
        client = get_client()
        
        if name == "get_oura_status":
            status = client.get_auth_status() if client.is_authenticated else {
                "authenticated": False,
                "method": None,
                "oauth_configured": get_oauth_manager().is_configured,
                "oauth_authorized": False,
                "pat_configured": False
            }
            
            if client.is_authenticated and client.test_connection():
                method_desc = (
                    "OAuth 2.0" if status["method"] == "oauth"
                    else "Personal Access Token"
                )
                text = f"✅ Oura connection successful!\n\n"
                text += f"Authentication method: {method_desc}\n"
                
                if status["method"] == "oauth" and "token_age_seconds" in status:
                    age_mins = status["token_age_seconds"] // 60
                    text += f"Token age: {age_mins} minutes\n"
                
                return [types.TextContent(type="text", text=text)]
            else:
                text = "❌ Not connected to Oura.\n\n"
                
                if status["oauth_configured"]:
                    if status["oauth_authorized"]:
                        text += "OAuth is configured and authorized, but connection failed.\n"
                        text += "Try using 'revoke_oauth_tokens' and re-authorizing.\n"
                    else:
                        text += "OAuth is configured but not authorized.\n"
                        text += "Use 'get_oauth_authorization_url' to start authorization.\n"
                elif status["pat_configured"]:
                    text += "Personal Access Token is configured but connection failed.\n"
                    text += "Please check your OURA_API_TOKEN in the .env file.\n"
                else:
                    text += "No authentication configured. Please either:\n"
                    text += "1. Set OURA_API_TOKEN in .env for Personal Access Token auth, or\n"
                    text += "2. Set OURA_CLIENT_ID and OURA_CLIENT_SECRET for OAuth\n"
                
                return [types.TextContent(type="text", text=text)]
        
        elif name == "get_sleep_data":
            if not client.is_authenticated:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ Not authenticated. Please configure authentication first using get_oura_status to see options."
                    )
                ]
            
            start_date = arguments.get("start_date")
            end_date = arguments.get("end_date")
            
            if not start_date or not end_date:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ Please provide both start_date and end_date in YYYY-MM-DD format."
                    )
                ]
            
            sleep_data = client.get_sleep_data(start_date, end_date)
            summary = format_sleep_summary(sleep_data)
            
            return [
                types.TextContent(
                    type="text",
                    text=f"Sleep data from {start_date} to {end_date}:\n\n{summary}"
                )
            ]
        
        elif name == "get_activity_data":
            if not client.is_authenticated:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ Not authenticated. Please configure authentication first using get_oura_status to see options."
                    )
                ]
            
            start_date = arguments.get("start_date")
            end_date = arguments.get("end_date")
            
            if not start_date or not end_date:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ Please provide both start_date and end_date in YYYY-MM-DD format."
                    )
                ]
            
            activity_data = client.get_activity_data(start_date, end_date)
            
            if not activity_data:
                return [
                    types.TextContent(
                        type="text",
                        text=f"No activity data found from {start_date} to {end_date}."
                    )
                ]
            
            summaries = []
            for day_data in activity_data:
                day = day_data.get('day', 'Unknown')
                steps = day_data.get('steps', 0)
                active_calories = day_data.get('active_calories', 0)
                total_calories = day_data.get('total_calories', 0)
                
                summary = f"Date: {day}\nSteps: {steps:,}\nActive Calories: {active_calories}\nTotal Calories: {total_calories}"
                summaries.append(summary)
            
            return [
                types.TextContent(
                    type="text",
                    text=f"Activity data from {start_date} to {end_date}:\n\n" + "\n\n---\n\n".join(summaries)
                )
            ]
        
        elif name == "get_readiness_data":
            if not client.is_authenticated:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ Not authenticated. Please configure authentication first using get_oura_status to see options."
                    )
                ]
            
            start_date = arguments.get("start_date")
            end_date = arguments.get("end_date")
            
            if not start_date or not end_date:
                return [
                    types.TextContent(
                        type="text",
                        text="❌ Please provide both start_date and end_date in YYYY-MM-DD format."
                    )
                ]
            
            readiness_data = client.get_readiness_data(start_date, end_date)
            
            if not readiness_data:
                return [
                    types.TextContent(
                        type="text",
                        text=f"No readiness data found from {start_date} to {end_date}."
                    )
                ]
            
            summaries = []
            for day_data in readiness_data:
                day = day_data.get('day', 'Unknown')
                score = day_data.get('score', 0)
                temperature_deviation = day_data.get('temperature_deviation', 0)
                
                summary = f"Date: {day}\nReadiness Score: {score}/100\nTemperature Deviation: {temperature_deviation:.2f}°C"
                summaries.append(summary)
            
            return [
                types.TextContent(
                    type="text",
                    text=f"Readiness data from {start_date} to {end_date}:\n\n" + "\n\n---\n\n".join(summaries)
                )
            ]
        
        else:
            return [
                types.TextContent(
                    type="text",
                    text=f"Unknown tool: {name}"
                )
            ]
            
    except Exception as e:
        return [
            types.TextContent(
                type="text",
                text=f"Error: {str(e)}"
            )
        ]

async def main():
    # Run the server using stdin/stdout streams
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="oura-mcp-server",
                server_version="0.1.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )

if __name__ == "__main__":
    asyncio.run(main()) 