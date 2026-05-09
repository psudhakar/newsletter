import os
from dotenv import load_dotenv

load_dotenv()


def _parse_bool(value: str, default: bool = True) -> bool:
    """Parse a boolean string from env var."""
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


class Config:
    # -------------------------------------------------------------------------
    # Source enable/disable toggles
    # -------------------------------------------------------------------------
    ENABLE_ROCKETCHAT = _parse_bool(os.getenv("ENABLE_ROCKETCHAT", "true"))
    ENABLE_SERVICENOW = _parse_bool(os.getenv("ENABLE_SERVICENOW", "false"))
    ENABLE_VIVA_ENGAGE = _parse_bool(os.getenv("ENABLE_VIVA_ENGAGE", "false"))

    # -------------------------------------------------------------------------
    # Rocket.Chat
    # -------------------------------------------------------------------------
    ROCKETCHAT_URL = os.getenv("ROCKETCHAT_URL", "http://localhost:3000")
    ROCKETCHAT_USER_ID = os.getenv("ROCKETCHAT_USER_ID", "")
    ROCKETCHAT_AUTH_TOKEN = os.getenv("ROCKETCHAT_AUTH_TOKEN", "")

    # -------------------------------------------------------------------------
    # ServiceNow Community
    # -------------------------------------------------------------------------
    SERVICENOW_BASE_URL = os.getenv("SERVICENOW_BASE_URL", "https://www.servicenow.com/community")
    # Stable Khoros site identifier — used in API and RSS URL paths
    SERVICENOW_SITE_KEY = os.getenv("SERVICENOW_SITE_KEY", "cgfwn76974")
    SERVICENOW_USERNAME = os.getenv("SERVICENOW_USERNAME", "")
    SERVICENOW_PASSWORD = os.getenv("SERVICENOW_PASSWORD", "")
    # Comma-separated list of board IDs (from the board URL: .../bd-p/<board-id>)
    SERVICENOW_COMMUNITIES = os.getenv("SERVICENOW_COMMUNITIES", "").split(",")

    # -------------------------------------------------------------------------
    # Viva Engage (Yammer) — placeholder for future implementation
    # -------------------------------------------------------------------------
    VIVA_ENGAGE_CLIENT_ID = os.getenv("VIVA_ENGAGE_CLIENT_ID", "")
    VIVA_ENGAGE_CLIENT_SECRET = os.getenv("VIVA_ENGAGE_CLIENT_SECRET", "")
    VIVA_ENGAGE_TENANT_ID = os.getenv("VIVA_ENGAGE_TENANT_ID", "")
    # Comma-separated list of community names/IDs to fetch
    VIVA_ENGAGE_COMMUNITIES = os.getenv("VIVA_ENGAGE_COMMUNITIES", "").split(",")

    # -------------------------------------------------------------------------
    # Newsletter (shared)
    # -------------------------------------------------------------------------
    DAYS_TO_FETCH = int(os.getenv("DAYS_TO_FETCH", "3"))

    # Rocket.Chat channels (kept for backward compatibility)
    CHANNELS = os.getenv("CHANNELS", "").split(",")

    # -------------------------------------------------------------------------
    # Ollama
    # -------------------------------------------------------------------------
    OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

    # -------------------------------------------------------------------------
    # Output
    # -------------------------------------------------------------------------
    DATA_DIR = os.getenv("DATA_DIR", "data")
    OUTPUT_DIR = os.getenv("OUTPUT_DIR", "output")

    # -------------------------------------------------------------------------
    # Token Limit
    # -------------------------------------------------------------------------
    CONTEXT_WINDOW_LIMIT = int(os.getenv("CONTEXT_WINDOW_LIMIT", "8192"))


config = Config()
