# Token Metadata Feature - Usage Guide

## Quick Start

### 1. Start the Backend
```bash
cd backend
uvicorn main:app --reload --port 8000
```

### 2. Start the MCP Server (optional, for full token analysis)
```bash
cd mcp_server
uvicorn main:app --reload --port 5006
```

### 3. Start the Frontend
```bash
cd frontend
npm install  # if needed
npm run dev
```

### 4. Access the Application
- **Home Page**: http://localhost:5173
  - Shows your SOL balance and SPL token balances with prices
  - Displays portfolio value (Price × Amount)
  
- **Token Checks Page**: http://localhost:5173/checks
  - Select a token to view detailed analysis
  - See price, supply, and holder concentration metrics

## Features Explained

**LLM Fallback:** If an MCP server is not available, the backend can use a configured OpenAI API key (`OPENAI_API_KEY`) and `OPENAI_MODEL` to perform token analysis and assessments. This allows the system to work without running the MCP server (useful for quick setups or smaller deployments).



### Home Page - Portfolio Overview

The SPL Tokens table now shows:

| Column | Description |
|--------|-------------|
| **Token** | Token name and mint address (shortened) |
| **Price** | Current price from Jupiter API (mainnet only) |
| **Amount** | Your balance of this token |
| **Value** | Total value = Price × Amount (USD) |

**Example:**
```
Token: USDC (Ey1i1A...c4Hw)
Price: $1.0000
Amount: 100.50
Value: $100.50
```

**Note:** If price shows "—", it means:
- You're on devnet (Jupiter only has mainnet prices)
- The token is not listed on Jupiter
- Network error (check browser console)

### Token Checks Page - Detailed Analysis

#### Token Metadata Card
Shows key information about the selected token:

- **Price**: Current market price
- **Total Supply**: Total tokens minted
- **Top 3 Holders**: Percentage held by 3 largest accounts
- **Top 10 Holders**: Percentage held by 10 largest accounts

#### Risk Interpretation

- **Top 3 Holders > 50%**: ⚠️ HIGH RISK
  - Few people control majority of supply
  - Potential rug pull risk
  
- **Top 3 Holders 20-50%**: 🟡 MEDIUM RISK
  - Moderate concentration
  - Monitor price movements
  
- **Top 3 Holders < 20%**: ✅ SAFER
  - Well-distributed supply
  - Lower rug pull risk

## API Reference

### Get Token Metadata
```
GET /api/token/metadata?mint={mint}&cluster={cluster}
```

**Parameters:**
- `mint` (required): Token mint address
- `cluster` (optional): Solana cluster (default: devnet)
  - `devnet`
  - `testnet`
  - `mainnet-beta`

**Response:**
```json
{
  "mint": "EPjFWaLb3odccccccccccccccccccccccccPgQQQQ",
  "cluster": "mainnet-beta",
  "analysis": {
    "decimals": 6,
    "supply_ui": 1000000.5,
    "mint_authority": null,
    "freeze_authority": "Auth...",
    "holder_top_3_ratio": 0.35,
    "holder_top_10_ratio": 0.52,
    "authority_hints": [...]
  },
  "price": {
    "mint": "EPjFWaLb3odccccccccccccccccccccccccPgQQQQ",
    "price": 1.0004,
    "confidence": 0.95,
    "lastUpdated": 1699564800000
  }
}
```

**Response on Devnet (no price):**
```json
{
  "mint": "...",
  "cluster": "devnet",
  "analysis": {...},
  "price": null  // Jupiter only supports mainnet
}
```

## Troubleshooting

### Prices Not Showing

**Problem**: Token prices show "—" on Home page

**Solutions:**
1. **Check Cluster**: Are you on mainnet?
   - Switch to mainnet-beta in your wallet settings
   - Devnet tokens don't have prices on Jupiter
   
2. **Check Token**: Is it a real token or custom devnet token?
   - USDC, SOL, USDT etc. should show prices on mainnet
   - Custom tokens may not be on Jupiter
   
3. **Check Network**: Is your backend running?
   ```bash
   curl http://localhost:8000/api/token/metadata?mint=EPjFWaLb3odccccccccccccccccccccccccPgQQQQ&cluster=mainnet-beta
   ```

### Portfolio Value Shows $0

**Problem**: Value calculation is incorrect

**Solutions:**
1. Check that both price and amount are displayed
2. Verify math: `Price × Amount = Value`
3. If amount shows but price shows "—", value will show "—"
4. Check browser console (F12) for errors

### Metadata Card Not Showing on Token Checks

**Problem**: Token Metadata card is blank or missing

**Solutions:**
1. Select a different token and go back
2. Click "Re-assess" button to trigger metadata fetch
3. Check browser network tab:
   - Request to `/api/token/metadata` should show 200 OK
4. Check that backend is running

## Configuration

### Default Cluster
The app defaults to **devnet**. To use mainnet:

1. Change in Phantom wallet settings
2. Or update frontend environment:
   ```javascript
   // In WalletContext.jsx or Home.jsx
   const [cluster, setCluster] = useState('mainnet-beta')
   ```

### Jupiter API (Optional Enhancement)

To enable Jupiter API key authentication (server-side only — do NOT put your key in the frontend):

1. Get API key: https://api.jup.ag
2. Add to backend `.env`:
   ```
   JUP_API_KEY=your_key_here
   ```
3. Update `backend/token_metadata.py` if you change the header name (the code uses `settings.jup_api_key` by default).

**Security note:** Never place `JUP_API_KEY` or `OPENAI_API_KEY` in `frontend/.env` (Vite exposes these values to the browser). Keep keys server-side and have the frontend call backend endpoints that proxy requests securely.

## Performance Tips

### For Many Tokens
If you have many tokens in your portfolio:

1. **Frontend caching** is automatic
   - Metadata fetched once per wallet/token change
   - No repeated requests for same token

2. **Backend optimization**
   - Add caching layer for Jupiter prices
   - Cache for 5-10 minutes to avoid rate limits

3. **Batch requests** (future)
   - Fetch prices for multiple tokens in single Jupiter call
   - Use Jupiter batch endpoint

## Examples

### Example 1: Check USDC on Mainnet
1. Switch to mainnet in Phantom
2. Go to Home page
3. Look for USDC in token list
4. Should show current USDC price (usually ~$1.00)

### Example 2: Analyze a Token
1. Go to Token Checks page
2. Select a token from the list
3. Check "Token Metadata" card
4. Look at Top 3 Holders ratio
5. If > 50%, it's risky; if < 20%, it's safer

### Example 3: Calculate Portfolio Value
1. Home page shows your tokens
2. Price × Amount = Value column
3. Sum all values for total portfolio worth
4. (Note: Portfolio total not yet summed in UI)

## Security Notes

⚠️ **Important:**
- Prices are fetched from Jupiter API in real-time
- Never trust a single price source for trading decisions
- Use multiple price sources for verification
- Token analysis is heuristic-based, not financial advice

## Support

For issues or questions:
1. Check browser console (F12) for error messages
2. Check backend logs for API errors
3. Verify `.env` configuration
4. Ensure backend and frontend are running

