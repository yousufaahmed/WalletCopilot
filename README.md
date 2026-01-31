# WalletCopilot

A modern FastAPI + React application template using `uv` for Python package management.

## Project Structure

```
.
├── backend/          # FastAPI backend application
│   ├── main.py      # FastAPI app entry point
│   └── config.py    # Application configuration
├── frontend/        # React frontend application
│   └── ...
├── pyproject.toml   # Python dependencies (uv)
└── README.md        # This file
```

## Prerequisites

- Python 3.11 or higher
- Node.js 18+ and npm/yarn/pnpm
- [uv](https://github.com/astral-sh/uv) - Install with: `pip install uv` or `curl -LsSf https://astral.sh/uv/install.sh | sh`

## Backend Setup (FastAPI)

1. Install dependencies using uv:
   ```bash
   uv sync
   ```

2. Activate the virtual environment:
   ```bash
   # On Windows (PowerShell)
   .\.venv\Scripts\Activate.ps1
   
   # On Unix/Mac
   source .venv/bin/activate
   ```

3. Run the FastAPI server:
   ```bash
   uv run uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
   ```

   Or using uv directly:
   ```bash
   uv run uvicorn backend.main:app --reload
   ```

The API will be available at `http://localhost:8000`

- API Documentation: `http://localhost:8000/docs`
- Alternative docs: `http://localhost:8000/redoc`

## MCP Server (optional)

A lightweight Model Context Protocol (MCP) server is included in the `mcp_server/` folder. It exposes small tools (analyze/chat) the LLM can call and can be run independently from the main backend.

Quick run (PowerShell):

```powershell
cd mcp_server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn mcp_server.main:app --reload --port 5006
# or: python -m mcp_server.main  (uses settings in `mcp_server/config.py`)
```

The MCP server will be available at `http://127.0.0.1:5006`.

Endpoints:
- `POST /analyze` - body `{ mint, cluster? }`
- `POST /chat` - body `{ message, context? }`
- `GET /tools` - list of available tool names

Settings (host/port and RPC URL) are configurable via `mcp_server/config.py` or a `.env` file placed in the `mcp_server/` folder. See `mcp_server/README.md` for more details.

## Frontend Setup (React)

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```

2. Install dependencies:
   ```bash
   npm install
   # or
   yarn install
   # or
   pnpm install
   ```

3. Start the development server:
   ```bash
   npm run dev
   # or
   yarn dev
   # or
   pnpm dev
   ```

The frontend will be available at `http://localhost:5173`

## Phantom Wallet Setup

- Install the Phantom browser extension from [phantom.app](https://phantom.app/).
- The app connects via the injected provider (`window.solana`) and uses Solana RPC to fetch:
  - SPL token balances (mint + amount)
  - Recent transaction history (recent signatures + parsed txs)
  - Token checks (basic on-chain “code checks” + “market/distribution”)

### Solana RPC configuration

By default the frontend uses Solana **devnet** (to match Phantom devnet). You can override the RPC URL:

Create `frontend/.env`:

```env
VITE_SOLANA_RPC_URL=https://api.devnet.solana.com
```

Then restart the frontend dev server.

### Token Checks page

Visit `http://localhost:5173/checks` to see a per-token analysis page:

- **Code Checks** (on-chain): mint authority, freeze authority, metadata mutability (best-effort), and Token-2022 transfer-fee status (template placeholder).
- **Market Checks** (best-effort): supply + top holder ratios from RPC, plus optional price from Jupiter.

### Optional: Jupiter price API

Jupiter Price API v3 requires an API key. If you provide one, create `frontend/.env`:

```env
VITE_JUP_API_KEY=your_key_here
```

Then restart the frontend dev server.

## Development

### Backend Development

- The backend uses `uv` for dependency management
- Add new dependencies: `uv add <package-name>`
- Add dev dependencies: `uv add --dev <package-name>`
- Update dependencies: `uv sync`
- Format code: `uv run black backend/`
- Lint code: `uv run ruff check backend/`

### Frontend Development

- The frontend uses Vite for fast development
- Hot module replacement is enabled by default
- API calls should target `http://localhost:8000`
- Phantom/Solana calls are made directly from the browser via `@solana/web3.js`

## Environment Variables

Create a `.env` file in the root directory for backend configuration:

```env
DEBUG=false
APP_NAME=WalletCopilot API
```

## API Endpoints

- `GET /` - Root endpoint
- `GET /api/health` - Health check
- `GET /api/hello` - Hello endpoint

## License

MIT
