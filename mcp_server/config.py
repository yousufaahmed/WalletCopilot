from pydantic_settings import BaseSettings


class MCPSettings(BaseSettings):
    host: str = "127.0.0.1"
    port: int = 5006
    solana_rpc_url: str = "https://api.devnet.solana.com"

    class Config:
        env_file = ".env"
        case_sensitive = False


settings = MCPSettings()
