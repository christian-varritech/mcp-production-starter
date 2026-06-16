# MCP Production Starter

**Stop duplicating tools across agents. Start shipping.**

A battle-tested starter kit for deploying Model Context Protocol (MCP) in production agentic systems. Based on real war stories from teams running 7+ agents with shared tool requirements.

## Why This Exists

From a [real production migration](https://towardsdatascience.com/the-protocol-that-cleaned-up-our-agent-architecture/) (June 2026):

> "Changing the schema meant touching four files, re-testing each agent separately, and hoping nothing downstream broke silently."

If you have:
- Multiple agents needing the same tools
- Tool definitions duplicated across orchestrators
- Human-in-the-loop gates wired into graph edges
- Teams blocked waiting on tool deployments

This repo is your escape hatch.

## What You Get

```
mcp-production-starter/
├── mcp_server/
│   ├── __init__.py
│   ├── server.py          # FastMCP server with 3 production tools
│   └── tools/
│       ├── analysis.py    # run_analysis with sandbox execution
│       ├── database.py    # write_to_db with audit logging
│       └── notify.py      # send_notification with rate limiting
├── langgraph_client/
│   ├── __init__.py
│   └── client.py          # LangGraph integration with session pinning
├── human_gate/
│   ├── __init__.py
│   └── gate.py            # Approval middleware (Slack/UI/audit)
├── config/
│   ├── sensitive_tools.yaml  # Declarative approval config
│   └── deployment.yaml       # Stdio vs HTTP deployment guide
├── tests/
│   ├── test_server.py
│   └── test_integration.py
├── GUIDE.md               # 1500-word deep dive
└── LICENSE                # MIT
```

## Quick Start

### 1. Install Dependencies

```bash
pip install mcp langchain-mcp-adapters langgraph langchain-google-vertexai
```

### 2. Run the MCP Server

```bash
# Local development (stdio transport)
python -m mcp_server.server

# Production deployment (HTTP transport)
python -m mcp_server.server --transport http --port 8080
```

### 3. Connect Your LangGraph Agent

```python
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import StateGraph, MessagesState

async def run(query: str):
    async with MultiServerMCPClient({
        "analyst-tools": {
            "command": "python",
            "args": ["-m", "mcp_server.server"],
            "transport": "stdio",
        }
    }) as client:
        tools = await client.get_tools()
        # Bind to your LLM, build graph, compile
        # See langgraph_client/client.py for full example
```

### 4. Add Human Approval Gates

Edit `config/sensitive_tools.yaml`:

```yaml
sensitive_tools:
  - write_to_db
  - send_notification
  - trigger_webhook

approval_channel: slack  # or "ui", "audit_queue"
```

No code changes needed. The gate reads this at runtime.

## Key Wins

| Before MCP | After MCP |
|------------|-----------|
| Tool defined in 4 places | Single source of truth |
| 3-team coordination for new tools | ML team deploys independently |
| Approval logic in graph edges | Declarative config file |
| Schema changes = risky deploys | Hot-reload, zero downtime |

## Transport Choice

**Stdio** (default):
- Single-digit ms latency
- No network, same process tree
- Perfect for local dev, single-machine deploys

**HTTP**:
- Independent service deployment
- Horizontal scaling, containerization
- Serverless-friendly (Cloud Run, Lambda)

Switch in one line:
```python
mcp.run(transport="streamable-http", host="0.0.0.0", port=8080)
```

## Production Gotchas

1. **Never print() to stdout** — MCP uses stdout for protocol messages. Use stderr for logging.

2. **Session pinning matters** — Default creates new session per tool call. For chained calls:
   ```python
   async with client.session("analyst-tools") as session:
       # Multiple calls reuse same handshake
   ```

3. **Tool descriptions are prompt engineering** — Vague docs = wrong tool calls. Treat them as critical UX.

4. **Checkpoint long-running workflows** — If approval takes 5 minutes, persist state and exit. Resume on decision.

## License

MIT — fork it, ship it, make it yours.

## Author

Varritech | christian@varritech.com

---

**Based on:** ["The Protocol That Cleaned Up Our Agent Architecture"](https://towardsdatascience.com/the-protocol-that-cleaned-up-our-agent-architecture/) (Towards Data Science, June 15, 2026)
