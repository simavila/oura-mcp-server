#!/usr/bin/env python3
"""MCP server for Oura Ring data access on Claude Desktop."""

import asyncio
import os
import sys
from typing import Any, Dict, List

# Add the src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server import NotificationOptions, Server
import mcp.server.stdio

from oura_mcp.oura_client import OuraClient
from oura_mcp.token_manager import TokenManager, AuthorizationRequired

server = Server("oura-mcp-server")

# Global client instance
oura_client = None
token_manager = TokenManager()


def get_client():
    """Get or create the Oura client."""
    global oura_client
    if oura_client is None:
        oura_client = OuraClient(token_manager=token_manager)
    return oura_client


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
            name="check_auth_status",
            description="Check the current Oura authentication status and token validity",
            inputSchema={
                "type": "object",
                "properties": {},
                "additionalProperties": False
            },
        ),
        types.Tool(
            name="get_oura_status",
            description="Check if Oura is connected and test the API connection",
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
        # Handle auth status check (doesn't require client)
        if name == "check_auth_status":
            info = token_manager.get_token_info()

            if info.get("authenticated"):
                status_text = (
                    f"Authenticated: Yes\n"
                    f"Token expires: {info.get('expires_at')} "
                    f"(in {info.get('days_remaining')} days)\n"
                    f"Scopes: {', '.join(info.get('scopes', []))}"
                )
            else:
                status_text = (
                    f"Authenticated: No\n"
                    f"{info.get('message', 'Run python oauth_setup.py to authorize.')}"
                )

            return [
                types.TextContent(
                    type="text",
                    text=status_text
                )
            ]

        # Get client for other tools
        client = get_client()

        if name == "get_oura_status":
            if client.test_connection():
                # Get additional info about auth method
                info = token_manager.get_token_info()
                if info.get("authenticated"):
                    auth_info = f"\nAuth: OAuth (expires in {info.get('days_remaining')} days)"
                else:
                    auth_info = "\nAuth: Personal Access Token"

                return [
                    types.TextContent(
                        type="text",
                        text=f"Oura connection successful! API is responding correctly.{auth_info}"
                    )
                ]
            else:
                return [
                    types.TextContent(
                        type="text",
                        text="Could not connect to Oura. Please check your authentication.\n"
                             "Run 'python oauth_setup.py' to authorize with OAuth."
                    )
                ]

        elif name == "get_sleep_data":
            start_date = arguments.get("start_date")
            end_date = arguments.get("end_date")

            if not start_date or not end_date:
                return [
                    types.TextContent(
                        type="text",
                        text="Please provide both start_date and end_date in YYYY-MM-DD format."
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
            start_date = arguments.get("start_date")
            end_date = arguments.get("end_date")

            if not start_date or not end_date:
                return [
                    types.TextContent(
                        type="text",
                        text="Please provide both start_date and end_date in YYYY-MM-DD format."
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
            start_date = arguments.get("start_date")
            end_date = arguments.get("end_date")

            if not start_date or not end_date:
                return [
                    types.TextContent(
                        type="text",
                        text="Please provide both start_date and end_date in YYYY-MM-DD format."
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

                summary = f"Date: {day}\nReadiness Score: {score}/100\nTemperature Deviation: {temperature_deviation:.2f}C"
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

    except AuthorizationRequired as e:
        return [
            types.TextContent(
                type="text",
                text=f"Authorization required: {str(e)}"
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
                server_version="0.2.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )

if __name__ == "__main__":
    asyncio.run(main())
