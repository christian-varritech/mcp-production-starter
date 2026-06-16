"""
Integration tests for MCP + LangGraph.

Run with: pytest tests/test_integration.py -v

Note: Requires running MCP server in background.
"""

import pytest
import asyncio
from langgraph_client.client import run_agent, gated_tool_call


@pytest.mark.asyncio
async def test_gated_tool_call_sensitive():
    """Test approval gate blocks sensitive tools."""
    # Mock execute function
    async def mock_execute(tool_name, args):
        return {"executed": True}

    # Simulate sensitive tool call
    result = await gated_tool_call(
        tool_name="write_to_db",
        arguments={"table": "test", "payload": {}},
        execute_fn=mock_execute
    )

    # Should be rejected (no approval in test environment)
    assert result["status"] in ["rejected", "timeout"]


@pytest.mark.asyncio
async def test_gated_tool_call_non_sensitive():
    """Test approval gate allows non-sensitive tools."""
    async def mock_execute(tool_name, args):
        return {"executed": True, "tool": tool_name}

    result = await gated_tool_call(
        tool_name="run_analysis",  # Not in SENSITIVE_TOOLS
        arguments={"code": "test", "dataset": "sales"},
        execute_fn=mock_execute
    )

    assert result["executed"] is True
    assert result["tool"] == "run_analysis"


@pytest.mark.asyncio
async def test_run_agent_basic():
    """Test basic agent execution with MCP tools."""
    query = "What tools are available?"

    # Note: This test requires MCP server running
    # Skip in CI or mock the client
    pytest.skip("Requires running MCP server")
