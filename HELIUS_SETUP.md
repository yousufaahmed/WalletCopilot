# Helius RPC Integration Guide

## Overview

WalletCopilot now supports **Helius RPC** for enhanced token and transaction data. Helius provides advanced features like:

- 🚀 **Better Performance** - Optimized RPC endpoints
- 📊 **Rich Metadata** - Token names, symbols, decimals, URIs
- 👥 **Holder Distribution** - Comprehensive holder analytics
- 📈 **NFT Detection** - Identify if a token is an NFT
- 🔍 **Enhanced Parsing** - Better transaction data enrichment

## Getting Started

### 1. Sign Up for Helius
1. Go to [https://www.helius.dev](https://www.helius.dev)
2. Create a free account
3. Copy your API key from the dashboard

### 2. Configure WalletCopilot

Add your Helius API key to `.env`:

```env
HELIUS_API_KEY=your_helius_api_key_here
```

### 3. Restart Backend

```bash
cd backend
uvicorn main:app --reload --port 8000
```

That's it! The backend will now use Helius for enhanced RPC calls.

## Features Enabled by Helius

### 1. Enhanced Token Metadata
- Token name and symbol directly from on-chain data
- Decimals, total supply with better precision
- Token URI for additional metadata

### 2. Improved Holder Distribution
- More accurate top holder percentages
- Total holder count
- Better concentration metrics for rug pull detection

### 3. Better Performance
- Faster RPC calls with Helius's optimized infrastructure
- Automatic retries and failover
- Higher rate limits for analysis

### 4. NFT Detection
- Identify if a token is actually an NFT (1 decimal, supply=1)
- Metaplex metadata support
- Creator and authority information

## Cluster Support

Helius supports all Solana clusters:

- **devnet** - Development and testing
- **testnet** - Staging environment  
- **mainnet-beta** - Production (real tokens)

Automatically configured based on your wallet settings.

## API Reference

### Available Helius Functions

```python
from backend.helius import (
    get_token_metadata_helius,           # Rich token metadata
    get_token_largest_accounts_helius,   # Top holders
    get_holder_distribution_helius,      # Full distribution analytics
    get_nft_metadata_helius,             # NFT-specific data
    get_helius_rpc_url                   # Get RPC endpoint URL
)
```

### Example: Get Token Metadata

```python
metadata = await get_token_metadata_helius(
    mint="EPjFWaLb3odccccccccccccccccccccccccPgQQQQ",
    cluster="mainnet-beta"
)
# Returns: {name, symbol, decimals, uri, ...}
```

## Configuration

### Optional Environment Variables

```env
# Required
HELIUS_API_KEY=your_api_key_here

# Already configured, but can customize:
SOLANA_RPC_URL=https://api.devnet.solana.com
```

### Fallback Behavior

If Helius API key is not configured:
- Backend uses standard Solana RPC automatically
- All features continue to work normally
- No configuration changes needed

## Pricing

**Helius Free Tier:**
- ✅ Up to 1M requests/month
- ✅ All clusters supported
- ✅ Enhanced RPC methods
- ✅ Perfect for development and small-scale analysis

**Helius Paid Tiers:**
- More requests/month
- Priority support
- Custom features

See [https://www.helius.dev/pricing](https://www.helius.dev/pricing) for details.

## Benefits for WalletCopilot

### Token Checks Page
- **Faster loading** - Helius RPC is optimized
- **Richer metadata** - Shows official token names
- **Better analytics** - Accurate holder concentration metrics
- **NFT support** - Detects NFT-like tokens

### Home Page Portfolio
- **Faster balance updates** - Helius caches frequently accessed data
- **Better metadata** - Token symbols and names confirmed on-chain
- **Accurate supply** - High-precision decimals from Helius

### Chat & Assessment
- **Context enrichment** - More accurate token information
- **Better LLM analysis** - Richer data for assessment engine

## Troubleshooting

### "Helius API key not found"
- Check that `HELIUS_API_KEY` is set in `.env`
- Restart backend after adding key
- Verify no typos in API key

### Falling back to standard RPC
- This is normal if Helius is rate-limited or down
- Backend automatically falls back
- All features continue working

### Rate Limiting
- Helius Free: 1M requests/month (~33k/day)
- For high-volume analysis, consider paid tier
- Backend caches results to reduce API calls

## Architecture

### RPC Call Flow

```
Token Checks Request
    ↓
Token Analyzer (backend/token_analyzer.py)
    ↓
Check for Helius API key (backend/helius.py)
    ↓
If configured → Use Helius RPC (fast, rich data)
If not → Use default Solana RPC (free, standard)
    ↓
Parse results and return to frontend
```

### Fallback Chain

1. **Helius RPC** (if HELIUS_API_KEY configured)
2. **Solana Standard RPC** (SOLANA_RPC_URL or default)
3. **Error handling** - Graceful degradation if both fail

## Advanced Usage

### Using Helius Directly

For custom integrations, import and use Helius functions:

```python
from backend.helius import get_token_metadata_helius

# In your endpoint
metadata = await get_token_metadata_helius(mint, cluster)
if metadata:
    # Use enriched metadata
    print(f"Token: {metadata.get('name')}")
```

### Monitoring Helius Usage

Check your Helius dashboard to see:
- API calls made
- Data throughput
- Performance metrics
- Rate limit status

## Support

- **Helius Docs**: [https://docs.helius.xyz](https://docs.helius.xyz)
- **WalletCopilot Issues**: Check GitHub for integration issues
- **Helius Support**: Contact Helius directly for API issues

## Next Steps

1. ✅ Sign up for Helius
2. ✅ Add API key to `.env`
3. ✅ Restart backend
4. ✅ Test on Token Checks page - should be faster!
5. 📊 Monitor analytics in Helius dashboard

Enjoy enhanced Solana data! 🚀

