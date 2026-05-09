"""
servicenow_client.py
~~~~~~~~~~~~~~~~~~~~
Fetches discussion posts from ServiceNow Community boards.

The ServiceNow Community (https://www.servicenow.com/community/) runs on the
Khoros/Lithium platform.  The standard Khoros REST API is accessible via:

    https://www.servicenow.com/community/s/cgfwn76974/api/2.0/...

where ``cgfwn76974`` is the stable Khoros site identifier for this deployment.
An RSS fallback is also available for boards that may restrict the API.

Board IDs can be found in board URLs:
    https://www.servicenow.com/community/<slug>/bd-p/<board-id>

Example board IDs:
    developer-forum, feedback-forum, now-platform-forum

Authentication:
    The API supports anonymous access for public boards.
    Provide SERVICENOW_USERNAME / SERVICENOW_PASSWORD in .env to access
    restricted boards (credentials are sent as basic auth).

Configuration (.env):
    SERVICENOW_BASE_URL=https://www.servicenow.com/community
    SERVICENOW_SITE_KEY=cgfwn76974
    SERVICENOW_USERNAME=        (leave blank for anonymous)
    SERVICENOW_PASSWORD=
    SERVICENOW_COMMUNITIES=developer-forum,now-platform-forum
"""

import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

from config import config


class ServiceNowClient:
    """Client for the ServiceNow Community (Khoros) REST API + RSS feeds."""

    def __init__(self):
        self.base_url = config.SERVICENOW_BASE_URL.rstrip("/")
        # Stable Khoros site key — read from config, fall back to known value
        self.site_key = getattr(config, "SERVICENOW_SITE_KEY", "cgfwn76974")
        self.username = config.SERVICENOW_USERNAME
        self.password = config.SERVICENOW_PASSWORD

        self.data_dir = Path(config.DATA_DIR) / "servicenow"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": "newsletter-bot/2.0",
        })
        if self.username and self.password:
            self.session.auth = (self.username, self.password)

    # ------------------------------------------------------------------
    # Internal API helpers
    # ------------------------------------------------------------------

    @property
    def _api_base(self) -> str:
        return f"{self.base_url}/s/{self.site_key}/api/2.0"

    @property
    def _rss_base(self) -> str:
        return f"{self.base_url}/s/{self.site_key}/rss"

    def _get(self, path: str, params: dict = None) -> dict:
        """GET against the Khoros REST API, raise on HTTP errors."""
        url = f"{self._api_base}{path}"
        r = self.session.get(url, params=params, timeout=30)
        if not r.ok:
            raise RuntimeError(
                f"HTTP {r.status_code} from {url}: {r.text[:200]}"
            )
        if not r.content:
            raise RuntimeError(f"Empty response body from {url}")
        try:
            return r.json()
        except Exception as exc:
            raise RuntimeError(
                f"Non-JSON response from {url}: {r.text[:300]}"
            ) from exc

    # ------------------------------------------------------------------
    # LiQL (REST API) fetching
    # ------------------------------------------------------------------

    def _liql_search(self, board_id: str, after_ts: str,
                     limit: int = 50, offset: int = 0) -> dict:
        """Execute a LiQL SELECT against the messages collection."""
        # Escape single quotes in board_id just in case
        safe_board = board_id.replace("'", "\\'")
        query = (
            f"SELECT id, subject, body, author.login, post_time, "
            f"view_href, kudos_sum_weight, replies_count "
            f"FROM messages "
            f"WHERE board.id = '{safe_board}' "
            f"AND depth = 0 "
            f"AND post_time >= '{after_ts}' "
            f"ORDER BY post_time DESC "
            f"LIMIT {limit} OFFSET {offset}"
        )
        print(f"    LiQL offset={offset}: {board_id}")
        return self._get("/search", params={"q": query})

    def _fetch_via_api(self, board_id: str, after_ts: str) -> list:
        """
        Paginate through REST API results for *board_id* since *after_ts*.
        Returns a list of normalised message dicts.
        """
        messages = []
        limit = 50
        offset = 0

        while True:
            result = self._liql_search(board_id, after_ts, limit, offset)
            data = result.get("data", {})
            items = data.get("items", [])

            if not items:
                print(f"    No more items (offset={offset}).")
                break

            print(f"    Got {len(items)} posts (offset={offset})")
            for item in items:
                messages.append({
                    "ts": item.get("post_time", ""),
                    "u": {"username": item.get("author", {}).get("login", "unknown")},
                    "msg": _strip_html(item.get("body", "")),
                    "subject": item.get("subject", ""),
                    "url": item.get("view_href", ""),
                    "kudos": item.get("kudos_sum_weight", 0),
                    "reply_count": item.get("replies_count", 0),
                })

            if len(items) < limit:
                break
            # Safety: also stop if total_size known and exhausted
            total = data.get("size", 0)
            if total and (offset + limit) >= total:
                break
            offset += limit

        return messages

    # ------------------------------------------------------------------
    # RSS fallback
    # ------------------------------------------------------------------

    def _fetch_via_rss(self, board_id: str, after_dt: datetime) -> list:
        """
        Fetch posts via RSS feed and filter by *after_dt* (UTC-aware datetime).
        Returns a list of normalised message dicts.
        """
        url = f"{self._rss_base}/board?board.id={board_id}"
        print(f"    RSS fallback: {url}")
        r = self.session.get(url, timeout=30)
        if not r.ok:
            raise RuntimeError(f"RSS feed returned HTTP {r.status_code} for {board_id}")
        if not r.content or not r.text.strip():
            raise RuntimeError(f"RSS feed is empty for {board_id}")

        messages = []
        try:
            root = ET.fromstring(r.content)
            ns = {"content": "http://purl.org/rss/1.0/modules/content/",
                  "dc": "http://purl.org/dc/elements/1.1/"}

            for item in root.findall(".//item"):
                pub_date_str = item.findtext("pubDate", "")
                try:
                    pub_dt = parsedate_to_datetime(pub_date_str)
                    # Ensure UTC-aware
                    if pub_dt.tzinfo is None:
                        pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                    if pub_dt < after_dt:
                        continue  # too old
                except Exception:
                    pass  # include if can't parse date

                title = item.findtext("title", "")
                link = item.findtext("link", "")
                desc_raw = (
                    item.findtext("content:encoded", "", ns)
                    or item.findtext("description", "")
                )
                author = item.findtext("dc:creator", "unknown", ns)
                iso_ts = pub_date_str  # keep as-is; normalise below

                messages.append({
                    "ts": iso_ts,
                    "u": {"username": author},
                    "msg": _strip_html(desc_raw),
                    "subject": title,
                    "url": link,
                    "kudos": 0,
                    "reply_count": 0,
                })
        except ET.ParseError as exc:
            raise RuntimeError(f"Could not parse RSS XML for {board_id}: {exc}") from exc

        print(f"    RSS returned {len(messages)} posts within date range")
        return messages

    # ------------------------------------------------------------------
    # Board title helper
    # ------------------------------------------------------------------

    def _board_title(self, board_id: str) -> str:
        """
        Try to get a human-readable board title via LiQL.
        Falls back to board_id on any error.
        """
        try:
            result = self._get(
                "/search",
                params={"q": f"SELECT title FROM boards WHERE id = '{board_id}'"}
            )
            items = result.get("data", {}).get("items", [])
            if items:
                return items[0].get("title", board_id)
        except Exception as exc:
            print(f"    Could not retrieve board title for '{board_id}': {exc}")
        return board_id

    # ------------------------------------------------------------------
    # Public interface (mirrors RocketChatClient)
    # ------------------------------------------------------------------

    def fetch_conversations(self, days: int = None) -> list:
        """
        Fetch discussions from all configured ServiceNow community boards
        for the last *days* days.

        Tries the LiQL REST API first; falls back to RSS if the API fails.
        Returns a list of conversation dicts compatible with the newsletter agent.
        """
        days = days or config.DAYS_TO_FETCH
        communities = [c.strip() for c in config.SERVICENOW_COMMUNITIES if c.strip()]

        if not communities:
            print("No ServiceNow communities configured. Set SERVICENOW_COMMUNITIES in .env")
            return []

        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=days)
        after_ts = cutoff_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        print(f"ServiceNow: fetching posts since {after_ts}")

        all_conversations = []

        for board_id in communities:
            print(f"\n  Board: {board_id}")
            try:
                board_title = self._board_title(board_id)
                print(f"  Title: {board_title}")

                # --- Try REST API ---
                try:
                    messages = self._fetch_via_api(board_id, after_ts)
                    method = "REST API"
                except Exception as api_err:
                    print(f"  REST API failed ({api_err}). Trying RSS fallback...")
                    messages = self._fetch_via_rss(board_id, cutoff_dt)
                    method = "RSS"

                print(f"  Fetched {len(messages)} posts via {method}.")

                conversation_data = {
                    "source": "servicenow",
                    "channel": board_id,
                    "channel_title": board_title,
                    "fetch_method": method,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "date_range": {
                        "oldest": after_ts,
                        "latest": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    },
                    "message_count": len(messages),
                    "messages": messages,
                }

                safe_name = board_id.replace("/", "_").replace(" ", "_")
                filename = (
                    self.data_dir
                    / f"{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                )
                with open(filename, "w", encoding="utf-8") as fh:
                    json.dump(conversation_data, fh, indent=2, ensure_ascii=False)

                all_conversations.append(conversation_data)
                print(f"  Saved to {filename}")

            except Exception as exc:
                print(f"  ERROR for board '{board_id}': {exc}")

        return all_conversations

    def load_conversations(self) -> list:
        """Load most recently cached conversation file per community board."""
        board_files: dict = {}
        for json_file in self.data_dir.glob("*.json"):
            parts = json_file.stem.rsplit("_", 2)
            board_key = parts[0] if len(parts) == 3 else json_file.stem
            existing = board_files.get(board_key)
            if existing is None or json_file.stat().st_mtime > existing.stat().st_mtime:
                board_files[board_key] = json_file

        conversations = []
        for board_key, json_file in board_files.items():
            with open(json_file, "r", encoding="utf-8") as fh:
                conversations.append(json.load(fh))
            print(f"  Loaded ServiceNow: {json_file.name}")

        return conversations


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def _strip_html(html: str) -> str:
    """
    Lightweight HTML → plain text: remove tags, decode common entities.
    Uses stdlib only (no BeautifulSoup required).
    """
    # Remove <script> and <style> blocks entirely
    html = re.sub(r"<(script|style)[^>]*>.*?</(script|style)>", " ", html,
                  flags=re.IGNORECASE | re.DOTALL)
    # Remove all remaining tags
    html = re.sub(r"<[^>]+>", " ", html)
    # Decode common HTML entities
    for entity, char in {
        "&amp;": "&", "&lt;": "<", "&gt;": ">",
        "&quot;": '"', "&#39;": "'", "&nbsp;": " ",
        "&mdash;": "—", "&ndash;": "–", "&hellip;": "…",
        "&#8230;": "…", "&#8211;": "–", "&#8212;": "—",
    }.items():
        html = html.replace(entity, char)
    # Collapse whitespace
    return re.sub(r"\s+", " ", html).strip()
