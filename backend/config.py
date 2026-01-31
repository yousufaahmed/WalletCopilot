from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    
    app_name: str = "WalletCopilot API"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Default Solana RPC used by server-side token analysis (can be overridden via env)
    solana_rpc_url: str = "https://api.devnet.solana.com"
    
    # Optional: Helius RPC API key for enhanced features (metadata, NFTs, transaction enrichment)
    helius_api_key: str | None = None

    # Optional: URL of an external MCP/LLM service that provides token authenticity checks.
    # Example: "http://localhost:5005/analyze" (POST JSON payload)
    mint_llm_mcp_url: str | None = None

    # Optional: URL of an external MCP/LLM service used for conversational chat about a portfolio.
    # Example: "http://localhost:5006/chat" (POST JSON payload)
    chat_mcp_url: str | None = None

    # Optional: Direct GPT/OpenAI API key (used as a fallback when `chat_mcp_url` is not set)
    openai_api_key: str | None = None
    # Optional: model to use for OpenAI API calls (default: gpt-3.5-turbo)
    openai_model: str = "gpt-3.5-turbo"

    # Optional: Jupiter API key for price lookups (set in backend .env)
    jup_api_key: str | None = None
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
