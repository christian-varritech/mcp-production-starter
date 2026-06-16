"""
Unit tests for MCP server tools.

Run with: pytest tests/test_server.py -v
"""

import pytest
import asyncio
from mcp_server.server import run_analysis, write_to_db, send_notification


@pytest.mark.asyncio
async def test_run_analysis_success():
    """Test run_analysis returns expected structure."""
    code = "output = {'test': 'data'}"
    result = await run_analysis(code, "sales")

    assert result["status"] == "success"
    assert "result" in result
    assert "execution_time_ms" in result


@pytest.mark.asyncio
async def test_run_analysis_invalid_dataset():
    """Test run_analysis handles invalid dataset gracefully."""
    code = "output = 42"
    result = await run_analysis(code, "invalid_dataset")

    # Should still succeed (mock implementation)
    assert result["status"] == "success"


@pytest.mark.asyncio
async def test_write_to_db_success():
    """Test write_to_db returns expected structure."""
    payload = {
        "created_by": "test-agent",
        "source_analysis_id": "test-123",
        "metric": "test_metric",
        "value": 100
    }
    result = await write_to_db("test_table", payload)

    assert result["status"] == "success"
    assert "record_id" in result
    assert "rows_affected" in result


@pytest.mark.asyncio
async def test_write_to_db_empty_payload():
    """Test write_to_db handles empty payload."""
    result = await write_to_db("test_table", {})

    assert result["status"] == "success"


@pytest.mark.asyncio
async def test_send_notification_slack():
    """Test send_notification to Slack channel."""
    result = await send_notification(
        channel="slack:#test-channel",
        message="Test notification",
        priority="normal"
    )

    assert result["status"] == "sent"
    assert "delivery_id" in result
    assert result["channel"] == "slack:#test-channel"


@pytest.mark.asyncio
async def test_send_notification_urgent():
    """Test send_notification with urgent priority."""
    result = await send_notification(
        channel="slack:#alerts",
        message="Urgent: Pipeline failed",
        priority="urgent"
    )

    assert result["status"] == "sent"


@pytest.mark.asyncio
async def test_send_notification_invalid_channel():
    """Test send_notification handles invalid channel format."""
    result = await send_notification(
        channel="invalid-format",
        message="Test"
    )

    # Should still succeed (mock implementation)
    assert result["status"] == "sent"
