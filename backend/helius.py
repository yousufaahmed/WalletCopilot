"""Helius RPC integration for enhanced token and transaction data."""
from typing import Any, Dict, List, Optional

try:
    import httpx
except Exception:
    httpx = None

from .config import settings


async def get_helius_rpc_url(cluster: str = "devnet") -> Optional[str]:
    """Get Helius RPC URL if API key is configured.

    Uses cluster-specific endpoints (devnet.helius-rpc.com, mainnet.helius-rpc.com)
    to ensure proper routing.
    """
    if not settings.helius_api_key:
        return None

    # Use cluster-specific subdomain
    if cluster == "mainnet-beta" or cluster == "mainnet":
        subdomain = "mainnet"
    else:
        subdomain = cluster  # devnet, testnet, etc.
    
    return f"https://{subdomain}.helius-rpc.com/?api-key={settings.helius_api_key}"


async def get_token_metadata_helius(mint: str, cluster: str = "devnet") -> Optional[Dict[str, Any]]:
    """Fetch enhanced token metadata from Helius API.
    
    Returns rich metadata including name, symbol, decimals, and URI.
    """
    if not settings.helius_api_key or not httpx:
        return None
    
    try:
        rpc_url = await get_helius_rpc_url(cluster)
        if not rpc_url:
            return None
        
        # Use Helius's enhanced RPC to get token metadata
        async with httpx.AsyncClient(timeout=5.0) as client:
            payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "getTokenMetadata",
                "params": [mint]
            }
            resp = await client.post(rpc_url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            
            if "result" in data:
                return data["result"]
    except Exception as e:
        print(f"Error fetching Helius token metadata: {e}")
    
    return None


async def get_token_largest_accounts_helius(
    mint: str, 
    cluster: str = "devnet",
    limit: int = 20
) -> Optional[List[Dict[str, Any]]]:
    """Fetch largest token accounts from Helius with enhanced data.
    
    Helius provides richer holder information than standard RPC.
    """
    if not settings.helius_api_key or not httpx:
        return None
    
    try:
        rpc_url = await get_helius_rpc_url(cluster)
        if not rpc_url:
            return None
        
        async with httpx.AsyncClient(timeout=5.0) as client:
            payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "getTokenLargestAccounts",
                "params": [mint, {"limit": limit}]
            }
            resp = await client.post(rpc_url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            
            if "result" in data and "value" in data["result"]:
                return data["result"]["value"]
    except Exception as e:
        print(f"Error fetching Helius largest accounts: {e}")
    
    return None


async def get_nft_metadata_helius(mint: str, cluster: str = "devnet") -> Optional[Dict[str, Any]]:
    """Fetch NFT/token metadata from Helius (detects if token is NFT/SPL standard)."""
    if not settings.helius_api_key or not httpx:
        return None
    
    try:
        rpc_url = await get_helius_rpc_url(cluster)
        if not rpc_url:
            return None
        
        async with httpx.AsyncClient(timeout=5.0) as client:
            # Helius has a dedicated endpoint for NFT metadata
            url = f"https://api.helius.xyz/v0/token-metadata?mint={mint}&api-key={settings.helius_api_key}"
            resp = await client.get(url)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        print(f"Error fetching Helius NFT metadata: {e}")
    
    return None


async def get_holder_distribution_helius(mint: str, cluster: str = "devnet") -> Optional[Dict[str, Any]]:
    """Get comprehensive holder distribution data from Helius."""
    if not settings.helius_api_key or not httpx:
        return None
    
    try:
        # Use Helius's enhanced holder distribution endpoint
        url = f"https://api.helius.xyz/v0/token-metadata?mint={mint}&api-key={settings.helius_api_key}"
        
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
            
            if data and "holders" in data:
                return {
                    "total_holders": data.get("total_holders"),
                    "top_holders": data.get("holders", []),
                    "supply_distribution": data.get("supply_distribution")
                }
    except Exception as e:
        print(f"Error fetching Helius holder distribution: {e}")
    
    return None
