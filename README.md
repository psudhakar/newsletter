# Multi-Source Community Newsletter Generator

An AI-powered agent that downloads discussions from **Rocket.Chat**, **ServiceNow Community**, and (soon) **Viva Engage**, then uses an Ollama LLM to generate per-channel Markdown newsletters and a unified HTML index.

## Features

- Fetch conversations from multiple sources, each independently toggled on/off
- Per-channel/community Markdown newsletters (one file per channel)
- Unified HTML index with sidebar navigation (by source → channel)
- Pluggable architecture — adding a new source is as easy as creating a new `*_client.py`
- Configurable time window (`DAYS_TO_FETCH`)
- Token-limit guard before each LLM call

## Supported Sources

| Source | Status | Toggle |
|---|---|---|
| Rocket.Chat | ✅ Implemented | `ENABLE_ROCKETCHAT` |
| ServiceNow Community | ✅ Implemented | `ENABLE_SERVICENOW` |
| Viva Engage | 🔧 Stub (see `viva_engage_client.py`) | `ENABLE_VIVA_ENGAGE` |

## Prerequisites

1. **Python 3.10+**
2. **Ollama** installed and running — <https://ollama.com>
3. Credentials for each enabled source (see Configuration below)

## Setup

```powershell
# 1. Create virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Pull the Ollama model
ollama pull llama3.2

# 4. Configure environment
copy .env.example .env
# Then edit .env with your credentials
```

## Configuration (`.env`)

```dotenv
# --- Source toggles ---
ENABLE_ROCKETCHAT=true
ENABLE_SERVICENOW=false
ENABLE_VIVA_ENGAGE=false

# --- Rocket.Chat ---
ROCKETCHAT_URL=https://your-rocketchat-instance.com
ROCKETCHAT_USER_ID=your_user_id
ROCKETCHAT_AUTH_TOKEN=your_personal_access_token
CHANNELS=general,support,devops

# --- ServiceNow Community ---
SERVICENOW_BASE_URL=https://community.servicenow.com
SERVICENOW_USERNAME=your_username
SERVICENOW_PASSWORD=your_password
SERVICENOW_COMMUNITIES=developer,itsm-forum

# --- Viva Engage (stub) ---
VIVA_ENGAGE_CLIENT_ID=...
VIVA_ENGAGE_CLIENT_SECRET=...
VIVA_ENGAGE_TENANT_ID=...
VIVA_ENGAGE_COMMUNITIES=my-community

# --- Shared ---
DAYS_TO_FETCH=3
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=llama3.2
OUTPUT_DIR=output
DATA_DIR=data
CONTEXT_WINDOW_LIMIT=8192
```

### Getting a Rocket.Chat Personal Access Token

1. Login → Profile → Personal Access Tokens
2. Create a new token, copy **User ID** and **Token**

### ServiceNow Community boards

Board IDs are the last path segment in the community URL.  
Example: `https://community.servicenow.com/community?id=developer` → board ID is `developer`

## Usage

```powershell
# Re-fetch conversations from all enabled sources and generate newsletters
python newsletter_agent.py --fetch-new

# Generate newsletters from locally cached conversations (no network calls)
python newsletter_agent.py
```

## Output

```
output/
├── newsletter_rocketchat_general_20260508_120000.md
├── newsletter_rocketchat_support_20260508_120001.md
├── newsletter_servicenow_developer_20260508_120002.md
└── newsletter_index_20260508_120003.html   ← Open this in a browser
```

Open `newsletter_index_*.html` in any browser for the full navigable report.

## Adding Viva Engage Support

1. Open `viva_engage_client.py`
2. Implement `_get_access_token()` — OAuth 2.0 client credentials against `login.microsoftonline.com`
3. Implement `_get_community_messages()` — call `GET /communities/{id}/messages` via Microsoft Graph
4. Set `ENABLE_VIVA_ENGAGE=true` in `.env`

## Project Structure

```
newsletter/
├── .env                      # Your configuration (create from .env.example)
├── .env.example              # Example configuration
├── config.py                 # Configuration loader (all settings + source toggles)
├── rocketchat_client.py      # Rocket.Chat API client
├── servicenow_client.py      # ServiceNow Community (Khoros) API client
├── viva_engage_client.py     # Viva Engage stub client
├── newsletter_agent.py       # Main orchestrator + HTML index generator
├── requirements.txt          # Python dependencies
├── data/                     # Cached conversations (JSON, per source)
│   ├── servicenow/
│   └── viva_engage/
└── output/                   # Generated newsletters
    ├── *.md                  # One Markdown file per channel/community
    └── *.html                # Unified HTML index
```

## Switching to AWS Bedrock

Replace `OllamaModel` in `newsletter_agent.py`:

```python
from strands.models import BedrockModel

bedrock_model = BedrockModel(
    model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
    region_name="us-east-1"
)
```

## License

MIT
