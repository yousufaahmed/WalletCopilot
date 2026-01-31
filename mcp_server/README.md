# WalletCopilot MCP Server

This lightweight service implements a simple Model Context Protocol (MCP)
server that provides small tools the LLM can call (on-chain mint analysis,
news heuristics, and a small conversational wrapper).

Run locally:

1. Create a venv and install deps:

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1  # Windows PowerShell
pip install -r requirements.txt
```

2. Start the server:

```bash
uvicorn mcp_server.main:app --reload --port 5006
```

3. Endpoints:
- `POST /analyze` - body `{ mint, cluster? }` - returns `available` and `result` with `analysis` and `summary`.
- `POST /chat` - body `{ message, context? }` - returns `available`, `answer`, and `sources`.
- `GET /tools` - list of available tool names.

Note: This is a minimal template to get started. Replace or extend the
logic in `tools.py` with richer tooling (metadata decoding, indexer
queries, alerts, oracles, etc.).
