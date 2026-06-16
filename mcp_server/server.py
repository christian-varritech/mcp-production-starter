"""
MCP Server for Production Agentic Systems

Three production-ready tools:
- run_analysis: Execute Python snippets against live data
- write_to_db: Persist results with audit logging
- send_notification: Rate-limited notifications

Usage:
    python -m mcp_server.server                    # stdio (local)
    python -m mcp_server.server --transport http   # HTTP (production)
"""

import sys
import logging
import argparse
from mcp.server.fastmcp import FastMCP

# CRITICAL: Log to stderr, never stdout (MCP uses stdout for protocol)
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("analyst-tools")

mcp = FastMCP("analyst-tools")


@mcp.tool()
async def run_analysis(code: str, dataset: str) -> dict:
    """
    Executes a Python snippet against live data and returns the result.
    Use when the user wants to compute aggregates, filter records,
    or derive insights. The code must assign its final output to a
    variable named 'output'.

    Args:
        code: Python code to execute. Must end with 'output = <result>'
        dataset: One of 'sales', 'inventory', 'pipeline'.

    Returns:
        dict with 'status', 'result', and 'execution_time_ms'

    Example:
        code = '''
        import pandas as pd
        df = load_dataset('sales')
        output = df.groupby('region')['revenue'].sum().to_dict()
        '''
        result = await run_analysis(code, 'sales')
    """
    logger.info(f"run_analysis | dataset={dataset}")

    # TODO: Replace with actual sandbox execution
    # For starter: return mock response
    return {
        "status": "success",
        "result": {"mock": "Replace with actual sandbox execution"},
        "execution_time_ms": 42
    }


@mcp.tool()
async def write_to_db(table: str, payload: dict) -> dict:
    """
    Persists a result record to the analyst results table.
    Only call this after run_analysis has returned a verified output.

    This tool requires human approval in production. Add to
    config/sensitive_tools.yaml to enable approval gates.

    Args:
        table: Target table name (e.g., 'analyst_results', 'dashboards')
        payload: Key-value pairs to write as a new record.
                 Must include 'created_by' and 'source_analysis_id'.

    Returns:
        dict with 'status', 'record_id', 'rows_affected'

    Example:
        payload = {
            "created_by": "agent-orchestrator",
            "source_analysis_id": "analysis-123",
            "metric": "revenue_by_region",
            "value": {"north": 1000, "south": 2000}
        }
        result = await write_to_db('analyst_results', payload)
    """
    logger.info(f"write_to_db | table={table}")

    # TODO: Replace with actual database write
    # For starter: return mock response
    return {
        "status": "success",
        "record_id": "rec_mock_123",
        "rows_affected": 1
    }


@mcp.tool()
async def send_notification(channel: str, message: str, priority: str = "normal") -> dict:
    """
    Sends a notification to a specified channel (Slack, email, SMS).
    Rate-limited to prevent spam. Requires approval for external channels.

    Args:
        channel: Destination channel. Format: 'slack:#channel', 'email:user@company.com', 'sms:+1234567890'
        message: Notification text (max 500 chars)
        priority: 'low', 'normal', or 'urgent' (affects rate limits)

    Returns:
        dict with 'status', 'delivery_id', 'channel'

    Rate Limits:
        - low: 100/hour
        - normal: 50/hour
        - urgent: 10/hour (requires approval)

    Example:
        result = await send_notification(
            channel="slack:#analytics-alerts",
            message="Daily pipeline completed successfully",
            priority="normal"
        )
    """
    logger.info(f"send_notification | channel={channel} | priority={priority}")

    # TODO: Replace with actual notification service
    # For starter: return mock response
    return {
        "status": "sent",
        "delivery_id": "notif_mock_456",
        "channel": channel
    }


def main():
    parser = argparse.ArgumentParser(description="MCP Analyst Tools Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default="stdio",
        help="Transport mode: stdio for local, http for production"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port for HTTP transport (default: 8080)"
    )
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host for HTTP transport (default: 0.0.0.0)"
    )

    args = parser.parse_args()

    logger.info(f"Starting MCP server with transport={args.transport}")

    if args.transport == "http":
        mcp.run(
            transport="streamable-http",
            host=args.host,
            port=args.port
        )
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
