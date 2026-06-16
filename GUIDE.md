# The Protocol That Cleaned Up Our Agent Architecture

*A practical guide to deploying MCP in production agentic systems*

---

## The Problem We Faced

A few weeks ago, the data team asked us to add two columns to a database table. Simple enough, right?

Except our "simple" update touched:
- Tool definition in the agent orchestrator
- A second version in the validation agent
- A third (outdated) version in a utility module from three sprints ago
- Human-in-the-loop approval logic wired directly into graph edges (one per tool)

Four files. Three agents. One schema change. And a prayer that nothing downstream broke.

We fixed it. But we asked ourselves: **why did we build it this way?**

The honest answer: we had no alternative. Tool calling in LangGraph is a local concern by design. You define tools where you need them. You own all the plumbing. This works fine with two agents. It becomes a nightmare with seven.

## Enter MCP

The **Model Context Protocol** (MCP) is an open standard from Anthropic (late 2024) that standardizes how AI agents discover and call tools. Instead of defining tools inside your orchestrator, you run them on a separate server. The agent connects at runtime, asks what's available, and gets a list back.

**Senior engineer objection:** *"Couldn't I just build a centralized tool registry?"*

Yes, you could. We did. Here's what MCP gives you that a bespoke registry doesn't:

1. **Interoperability boundary** — Any MCP-compatible client connects to your server. LangGraph today, a different framework next year. TypeScript client calls your Python server without extra integration.

2. **Team ownership clarity** — ML team owns tools. Application team owns the graph. Clean contract, no shared codebase.

3. **Deployment flexibility** — Stdio for local, HTTP for production. Switch in one line.

## Building the MCP Server

The Python SDK ships with **FastMCP**, which handles schema generation from type hints and manages protocol lifecycle.

```python
import sys
import logging
from mcp.server.fastmcp import FastMCP

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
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
        code: Python code to execute.
        dataset: One of 'sales', 'inventory', 'pipeline'.
    """
    logger.info(f"run_analysis | dataset={dataset}")
    return await execute_in_sandbox(code, dataset)

@mcp.tool()
async def write_to_db(table: str, payload: dict) -> dict:
    """
    Persists a result record to the analyst results table.
    Only call this after run_analysis has returned a verified output.

    Args:
        table: Target table name.
        payload: Key-value pairs to write as a new record.
    """
    logger.info(f"write_to_db | table={table}")
    return await persist_result(table, payload)

if __name__ == "__main__":
    mcp.run(transport="stdio")
```

**Critical:** Never write to stdout. MCP uses stdout as its communication channel. Any stray `print()` corrupts the message stream in confusing ways. Use stderr for logging.

## Stdio vs HTTP: The Real Difference

Most guides skip this. Here's what actually matters:

**Stdio:**
- Server runs as subprocess of client
- Single-digit ms latency, no network
- Setup: minimal
- Use for: local dev, single-machine deploys, same process tree

**Streamable HTTP:**
- Server runs as independent service
- Deploy as container, scale horizontally
- Serverless-friendly (Cloud Run, Lambda)
- Switch: `mcp.run(transport="streamable-http", host="0.0.0.0", port=8080)`

For data residency requirements, an MCP server running on-premise with tools that never touch external APIs gives you a clean compliance story. The protocol doesn't care where the server runs.

## Connecting to LangGraph

The `langchain-mcp-adapters` library manages subprocess lifecycle, performs the tool discovery handshake, and translates MCP schemas into LangChain-compatible tools.

```python
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import StateGraph, MessagesState, START
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_google_vertexai import ChatVertexAI

llm = ChatVertexAI(
    model="gemini-2.5-flash",
    temperature=0,
    max_tokens=None
)

async def run(query: str):
    async with MultiServerMCPClient({
        "analyst-tools": {
            "command": "python",
            "args": ["./mcp_server.py"],
            "transport": "stdio",
        }
    }) as client:

        tools = await client.get_tools()
        llm_with_tools = llm.bind_tools(tools)

        def agent_node(state: MessagesState):
            return {"messages": [llm_with_tools.invoke(state["messages"])]}

        graph = StateGraph(MessagesState)
        graph.add_node("agent", agent_node)
        graph.add_node("tools", ToolNode(tools))
        graph.add_edge(START, "agent")
        graph.add_conditional_edges("agent", tools_condition)
        graph.add_edge("tools", "agent")

        app = graph.compile()
        result = await app.ainvoke({
            "messages": [{"role": "user", "content": query}]
        })

        print(result["messages"][-1].content)
```

**Pro tip:** `tools_condition` is a built-in LangGraph module that checks whether the last message contains tool calls. Use it instead of writing custom routing — it handles edge cases you'll miss.

**Performance note:** `MultiServerMCPClient` creates a new MCP session per tool call by default. For a single request making five sequential tool calls, that's five handshakes. Fine for stdio on the same machine, noticeable on HTTP with a remote server.

For production workloads with chained tool calls:

```python
async with client.session("analyst-tools") as session:
    # Multiple calls reuse same handshake
```

## Human-in-the-Loop at the Protocol Boundary

This is where MCP shines.

**Before MCP:** Approval gate lived in the graph. We used `interrupt_before` on specific nodes, wired custom confirmation logic into graph edges, and updated the UI every time a new sensitive tool was added. Three-team coordination exercise.

**After MCP:** The gate moves to a single layer between the LangGraph executor and the MCP client. Any tool matching the sensitivity policy hits the gate before reaching the server. The graph has no knowledge of it.

```python
SENSITIVE_TOOLS = frozenset({"write_to_db", "send_notification", "trigger_webhook"})

async def gated_call(tool_name: str, arguments: dict, execute) -> dict:
    if tool_name in SENSITIVE_TOOLS:
        # In production: push to Slack / internal UI / audit queue
        print(f"\nAPPROVAL REQUIRED {tool_name}")
        print(f"Arguments: {arguments}")
        decision = input("Approve? (y/n): ").strip().lower()

        if decision != "y":
            return {
                "status": "rejected",
                "reason": f"Operator declined '{tool_name}'."
            }

    return await execute(tool_name, arguments)
```

In production, load `SENSITIVE_TOOLS` from a config file at startup. Product and compliance teams can update it without a code deployment.

```yaml
# config/sensitive_tools.yaml
sensitive_tools:
  - write_to_db
  - send_notification
  - trigger_webhook
  - delete_records  # Added by compliance team, no deploy needed

approval_channel: slack
slack_channel: "#agent-approvals"
```

## What Breaks in Production (and Why)

### 1. Server Crashes Mid-Execution

The client receives an error on the next tool call. LangGraph's `ToolNode` surfaces this back to the LLM as a tool error message. Whether the model recovers or loops depends on your system prompt.

**Fix:** Log subprocess stderr separately so you can see what killed the server. Without it, debugging is guesswork.

### 2. LLM Calls the Wrong Tool

MCP doesn't protect you from this. If tool descriptions are vague or overlap, the model makes wrong routing decisions.

We spent considerable time tuning docstrings because poorly-worded descriptions caused `write_to_db` to get called before `run_analysis` finished.

**Treat tool descriptions as a prompt engineering problem.**

### 3. Approval Gate on Long-Running Workflows

If a human needs to approve a tool call and it takes five minutes, the agent graph is suspended waiting.

**Fix:** LangGraph supports persisting graph state via checkpointing. Let the process exit and resume when the decision arrives. More involved, but the right architecture for workflows that can't block a thread indefinitely.

## The Impact

We migrated seven tools to the server. Three are approval-gated. The orchestrator that calls them has no knowledge of what any of them do.

**Results:**
- ✅ Eliminated tool duplication — `run_analysis` defined in one place, serving seven workflows
- ✅ Schema updates = change server, consumers pick it up automatically
- ✅ New capabilities deployed in hours, not sprints (added `generate_visualisation` tool, agent used it next day)
- ✅ Clear team ownership — ML team owns tools, application team owns graph, clean contract between them

## What MCP Doesn't Fix

Be clear about this:

- ❌ Won't make unreliable tools reliable
- ❌ Won't help the LLM make better routing decisions if descriptions are bad
- ❌ Doesn't replace observability — you still need to log tool calls and trace execution paths

The structure makes these easier to instrument. But the work is still yours.

## Conclusion

By transitioning to MCP and moving tools out of our local agent orchestrator into a dedicated server, we:

1. Cleaned up our codebase
2. Decoupled engineering constraints
3. Made the whole agentic system easy to deploy

The ML team can now deploy and version tools independently without touching the application graph.

If you're running multiple agents with overlapping tool requirements, MCP isn't an emergency — but it's the cleanest path to sanity we've found.

---

**Further Reading:**
- [MCP Specification](https://modelcontextprotocol.io)
- [FastMCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [LangChain MCP Adapters](https://github.com/langchain-ai/langchain-mcp-adapters)

**Author:** Varritech | christian@varritech.com  
**License:** MIT
