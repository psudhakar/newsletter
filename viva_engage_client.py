"""
viva_engage_client.py
~~~~~~~~~~~~~~~~~~~~~
Placeholder client for Microsoft Viva Engage (formerly Yammer).

This module mirrors the interface of rocketchat_client and servicenow_client
so the newsletter agent can call it uniformly.  The actual Microsoft Graph /
Viva Engage API calls are stubbed out with clear TODO markers for future
implementation.

Microsoft Graph Viva Engage API reference:
  https://learn.microsoft.com/en-us/graph/api/resources/engage-api-overview
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from config import config


class VivaEngageClient:
    """Placeholder client for Microsoft Viva Engage communities."""

    def __init__(self):
        self.client_id = config.VIVA_ENGAGE_CLIENT_ID
        self.client_secret = config.VIVA_ENGAGE_CLIENT_SECRET
        self.tenant_id = config.VIVA_ENGAGE_TENANT_ID
        self.data_dir = Path(config.DATA_DIR) / "viva_engage"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Authentication (TODO)
    # ------------------------------------------------------------------

    def _get_access_token(self) -> str:
        """
        TODO: Obtain an OAuth 2.0 access token from Microsoft Identity Platform.

        Example using client credentials flow:
            POST https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token
            Body: client_id, client_secret, scope=https://graph.microsoft.com/.default,
                  grant_type=client_credentials

        Returns the access token string.
        """
        raise NotImplementedError(
            "Viva Engage authentication is not yet implemented. "
            "Please implement _get_access_token() in viva_engage_client.py."
        )

    # ------------------------------------------------------------------
    # Community / Thread fetching (TODO)
    # ------------------------------------------------------------------

    def _get_community_messages(self, community_id: str, after_ts: str) -> list:
        """
        TODO: Fetch messages from a Viva Engage community using Microsoft Graph.

        Relevant Graph endpoints:
          GET /communities/{community-id}/messages
          GET /communities/{community-id}/threads

        Filter by createdDateTime >= after_ts using $filter query parameter.
        """
        raise NotImplementedError(
            "Viva Engage message fetching is not yet implemented."
        )

    # ------------------------------------------------------------------
    # Public interface (mirrors RocketChatClient / ServiceNowClient)
    # ------------------------------------------------------------------

    def fetch_conversations(self, days: int = None) -> list:
        """
        Fetch discussions from all configured Viva Engage communities
        for the last *days* days.

        NOTE: Currently raises NotImplementedError.
              Implement _get_access_token() and _get_community_messages()
              to activate this source.
        """
        days = days or config.DAYS_TO_FETCH
        communities = [c.strip() for c in config.VIVA_ENGAGE_COMMUNITIES if c.strip()]

        if not communities:
            print("No Viva Engage communities configured. Set VIVA_ENGAGE_COMMUNITIES in .env")
            return []

        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=days)
        after_ts = cutoff_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        all_conversations = []

        for community_id in communities:
            print(f"\nFetching Viva Engage community: {community_id} ...")
            try:
                raw_messages = self._get_community_messages(community_id, after_ts)

                messages = []
                for msg in raw_messages:
                    messages.append({
                        "ts": msg.get("createdDateTime", ""),
                        "u": {"username": msg.get("from", {}).get("user", {}).get("displayName", "unknown")},
                        "msg": msg.get("body", {}).get("content", ""),
                        "subject": msg.get("subject", ""),
                        "url": msg.get("webUrl", ""),
                    })

                conversation_data = {
                    "source": "viva_engage",
                    "channel": community_id,
                    "channel_title": community_id,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "date_range": {
                        "oldest": after_ts,
                        "latest": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    },
                    "message_count": len(messages),
                    "messages": messages,
                }

                safe_name = community_id.replace("/", "_").replace(" ", "_")
                filename = (
                    self.data_dir
                    / f"{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                )
                with open(filename, "w", encoding="utf-8") as fh:
                    json.dump(conversation_data, fh, indent=2, ensure_ascii=False)

                all_conversations.append(conversation_data)
                print(f"  Saved {len(messages)} messages to {filename}")

            except NotImplementedError as nie:
                print(f"  [STUB] {nie}")
            except Exception as exc:
                print(f"  Error fetching from Viva Engage community '{community_id}': {exc}")

        return all_conversations

    def load_conversations(self) -> list:
        """Load the most recently cached conversation file per community."""
        community_files: dict = {}
        for json_file in self.data_dir.glob("*.json"):
            parts = json_file.stem.rsplit("_", 2)
            key = parts[0] if len(parts) == 3 else json_file.stem
            existing = community_files.get(key)
            if existing is None or json_file.stat().st_mtime > existing.stat().st_mtime:
                community_files[key] = json_file

        conversations = []
        for key, json_file in community_files.items():
            with open(json_file, "r", encoding="utf-8") as fh:
                conversations.append(json.load(fh))
            print(f"  Loaded Viva Engage: {json_file.name}")

        return conversations
