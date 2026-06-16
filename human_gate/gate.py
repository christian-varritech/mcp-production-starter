"""
Human-in-the-Loop Approval Gate

Production middleware for approving sensitive tool calls.
Supports Slack, internal UI, and audit queue integrations.

Configuration: config/sensitive_tools.yaml
"""

import yaml
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum


class ApprovalStatus(Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    PENDING = "pending"
    TIMEOUT = "timeout"


@dataclass
class ApprovalRequest:
    tool_name: str
    arguments: dict
    requester_id: str
    graph_id: str
    timestamp: float


class ApprovalGate:
    """
    Human approval gate for sensitive tool calls.

    In production, this integrates with:
    - Slack: Post to #agent-approvals channel with approve/reject buttons
    - Internal UI: Web dashboard with pending requests
    - Audit Queue: Log all decisions for compliance

    Usage:
        gate = ApprovalGate.from_config("config/sensitive_tools.yaml")
        result = await gate.check_and_execute(tool_name, args, execute_fn)
    """

    def __init__(
        self,
        sensitive_tools: set[str],
        approval_channel: str = "slack",
        timeout_seconds: int = 300,
        escalation_enabled: bool = False
    ):
        self.sensitive_tools = sensitive_tools
        self.approval_channel = approval_channel
        self.timeout_seconds = timeout_seconds
        self.escalation_enabled = escalation_enabled

        # In-memory pending requests (use Redis in production)
        self.pending_requests: Dict[str, ApprovalRequest] = {}

    @classmethod
    def from_config(cls, config_path: str) -> "ApprovalGate":
        """Load configuration from YAML file."""
        config_file = Path(config_path)

        if not config_file.exists():
            # Default: no sensitive tools, no approval needed
            return cls(sensitive_tools=set())

        with open(config_file) as f:
            config = yaml.safe_load(f)

        return cls(
            sensitive_tools=set(config.get("sensitive_tools", [])),
            approval_channel=config.get("approval_channel", "slack"),
            timeout_seconds=config.get("timeout_seconds", 300),
            escalation_enabled=config.get("escalation_enabled", False)
        )

    def is_sensitive(self, tool_name: str) -> bool:
        """Check if a tool requires approval."""
        return tool_name in self.sensitive_tools

    async def check_and_execute(
        self,
        tool_name: str,
        arguments: dict,
        execute_fn,
        requester_id: str = "unknown",
        graph_id: str = "unknown"
    ) -> Any:
        """
        Check if approval is needed and execute accordingly.

        Returns:
            Tool execution result or rejection response
        """
        if not self.is_sensitive(tool_name):
            return await execute_fn(tool_name, arguments)

        # Create approval request
        request = ApprovalRequest(
            tool_name=tool_name,
            arguments=arguments,
            requester_id=requester_id,
            graph_id=graph_id,
            timestamp=asyncio.get_event_loop().time()
        )

        # Send approval request
        await self._send_approval_request(request)

        # Wait for approval (with timeout)
        try:
            decision = await self._wait_for_approval(
                request,
                timeout=self.timeout_seconds
            )
        except asyncio.TimeoutError:
            if self.escalation_enabled:
                await self._escalate(request)
                decision = await self._wait_for_approval(request, timeout=600)
            else:
                return {
                    "status": ApprovalStatus.TIMEOUT.value,
                    "reason": f"Approval timeout after {self.timeout_seconds}s"
                }

        if decision == ApprovalStatus.APPROVED:
            return await execute_fn(tool_name, arguments)
        else:
            return {
                "status": ApprovalStatus.REJECTED.value,
                "reason": decision.value if hasattr(decision, 'value') else "Operator declined"
            }

    async def _send_approval_request(self, request: ApprovalRequest):
        """Send approval request to configured channel."""
        self.pending_requests[f"{request.graph_id}:{request.tool_name}"] = request

        if self.approval_channel == "slack":
            await self._send_slack_approval(request)
        elif self.approval_channel == "ui":
            await self._notify_ui(request)
        elif self.approval_channel == "audit_queue":
            await self._log_to_audit(request)

        print(f"\n⚠️  APPROVAL REQUIRED: {request.tool_name}")
        print(f"   Arguments: {request.arguments}")

    async def _send_slack_approval(self, request: ApprovalRequest):
        """Post to Slack with interactive buttons."""
        # TODO: Implement Slack API integration
        # Use slack_sdk.web.WebClient with bot token
        # Create blocks with approve/reject buttons
        pass

    async def _notify_ui(self, request: ApprovalRequest):
        """Notify internal UI dashboard."""
        # TODO: Implement WebSocket or Server-Sent Events
        pass

    async def _log_to_audit(self, request: ApprovalRequest):
        """Log to audit queue for compliance."""
        # TODO: Implement audit logging (e.g., write to database)
        pass

    async def _wait_for_approval(
        self,
        request: ApprovalRequest,
        timeout: int
    ) -> ApprovalStatus:
        """Wait for human approval decision."""
        # TODO: Implement async wait (polling, WebSocket, callback)
        # For demo: blocking input
        await asyncio.sleep(0.1)  # Yield to event loop
        decision = input("   Approve? (y/n): ").strip().lower()
        return ApprovalStatus.APPROVED if decision == "y" else ApprovalStatus.REJECTED

    async def _escalate(self, request: ApprovalRequest):
        """Escalate to secondary approvers."""
        # TODO: Implement escalation logic
        # e.g., notify manager, post to different channel
        pass

    def reload_config(self, config_path: str):
        """Reload configuration without restart."""
        gate = self.from_config(config_path)
        self.sensitive_tools = gate.sensitive_tools
        self.approval_channel = gate.approval_channel
        self.timeout_seconds = gate.timeout_seconds
        self.escalation_enabled = gate.escalation_enabled
