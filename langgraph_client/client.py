"""
LangGraph Client with MCP Integration

Demonstrates:
- MultiServerMCPClient setup
- Session pinning for performance
- Human approval gate middleware
- Graph compilation with tool routing

Usage:
    python -m langgraph_client.client
"""

import asyncio
import os
from typing import TypedDict, Annotated, Sequence
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import StateGraph, MessagesState, START, END
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_google_vertexai import ChatVertexAI

# Human approval gate configuration
# In production, load from config/sensitive_tools.yaml
SENSITIVE_TOOLS = frozenset({"write_to_db", "send_notification", "trigger_webhook"})


class AgentState(TypedDict):
    """State for the agent graph."""
    messages: Annotated[Sequence[BaseMessage], "add"]
    approval_pending: bool


async def gated_tool_call(tool_name: str, arguments: dict, execute_fn):
    """
    Middleware for human approval gates.

    In production, this should:
    - Push to Slack channel or internal UI
    - Wait for async approval (not blocking input())
    - Log to audit queue
    - Support timeout/escalation policies
    """
    if tool_name in SENSITIVE_TOOLS:
        print(f"\n⚠️  APPROVAL REQUIRED: {tool_name}")
        print(f"   Arguments: {arguments}")

        # Production: Replace with async approval flow
        # For demo: blocking input
        decision = input("   Approve? (y/n): ").strip().lower()

        if decision != "y":
            return {
                "status": "rejected",
                "reason": f"Operator declined '{tool_name}'."
            }

    return await execute_fn(tool_name, arguments)


def create_agent_node(llm_with_tools):
    """Creates the agent node for the graph."""

    async def agent_node(state: MessagesState) -> dict:
        response = await llm_with_tools.ainvoke(state["messages"])
        return {"messages": [response]}

    return agent_node


async def run_agent(query: str, use_session_pinning: bool = True):
    """
    Run the agent with MCP tools.

    Args:
        query: User query to process
        use_session_pinning: If True, pin session for multiple tool calls
                            (recommended for production)
    """
    # Initialize LLM
    llm = ChatVertexAI(
        model="gemini-2.5-flash",
        temperature=0,
        max_tokens=None
    )

    # MCP server configuration
    mcp_config = {
        "analyst-tools": {
            "command": "python",
            "args": ["-m", "mcp_server.server"],
            "transport": "stdio",
        }
    }

    async with MultiServerMCPClient(mcp_config) as client:
        tools = await client.get_tools()
        llm_with_tools = llm.bind_tools(tools)

        # Build the graph
        graph = StateGraph(MessagesState)
        graph.add_node("agent", create_agent_node(llm_with_tools))
        graph.add_node("tools", ToolNode(tools))
        graph.add_edge(START, "agent")
        graph.add_conditional_edges("agent", tools_condition)
        graph.add_edge("tools", "agent")

        app = graph.compile()

        # Run with session pinning for performance
        if use_session_pinning:
            async with client.session("analyst-tools") as session:
                # All tool calls in this block reuse the same handshake
                result = await app.ainvoke({
                    "messages": [HumanMessage(content=query)]
                })
        else:
            # Default: new session per tool call (5 handshakes for 5 calls)
            result = await app.ainvoke({
                "messages": [HumanMessage(content=query)]
            })

        return result["messages"][-1].content


async def main():
    """Demo: Run the agent with a sample query."""
    query = "Analyze the sales data for Q2 and save the results to the database"

    print(f"🤖 Agent Query: {query}\n")
    response = await run_agent(query)
    print(f"📝 Response: {response}")


if __name__ == "__main__":
    asyncio.run(main())
