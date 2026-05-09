import requests
import json
from datetime import datetime, timedelta
from pathlib import Path
from config import config

class RocketChatClient:
    def __init__(self):
        self.base_url = config.ROCKETCHAT_URL
        self.user_id = config.ROCKETCHAT_USER_ID
        self.auth_token = config.ROCKETCHAT_AUTH_TOKEN
        self.headers = {
            "X-User-Id": self.user_id,
            "X-Auth-Token": self.auth_token,
            "Content-Type": "application/json"
        }
        self.data_dir = Path(config.DATA_DIR)
        self.data_dir.mkdir(exist_ok=True)
    
    def _make_request(self, endpoint, params=None, method="GET", data=None):
        """Make authenticated request to Rocket.Chat API"""
        url = f"{self.base_url}/api/v1/{endpoint}"
        if method == "GET":
            response = requests.get(url, headers=self.headers, params=params)
        else:
            response = requests.post(url, headers=self.headers, json=data)
        response.raise_for_status()
        return response.json()
    
    def get_channel_history(self, room_id, oldest=None, latest=None, count=100, offset=0):
        """Fetch messages from a channel with pagination"""
        params = {
            "roomId": room_id,
            "count": count,
            "offset": offset
        }
        if oldest:
            params["oldest"] = oldest
        if latest:
            params["latest"] = latest
        
        print(f"  API call: channels.history with offset={offset}, count={count}")
        result = self._make_request("channels.history", params=params)
        messages = result.get("messages", [])
        print(f"  API returned {len(messages)} messages")
        return messages
    
    def get_group_history(self, room_id, oldest=None, latest=None, count=100, offset=0):
        """Fetch messages from a private group with pagination"""
        params = {
            "roomId": room_id,
            "count": count,
            "offset": offset
        }
        if oldest:
            params["oldest"] = oldest
        if latest:
            params["latest"] = latest
        
        print(f"  API call: groups.history with offset={offset}, count={count}")
        result = self._make_request("groups.history", params=params)
        messages = result.get("messages", [])
        print(f"  API returned {len(messages)} messages")
        return messages
    
    def get_all_messages(self, room_id, oldest=None, latest=None, is_group=False):
        """Fetch ALL messages using pagination"""
        all_messages = []
        offset = 0
        count = 100  # Messages per request
        
        while True:
            print(f"\n  Pagination loop: offset={offset}")
            
            if is_group:
                messages = self.get_group_history(room_id, oldest, latest, count, offset)
            else:
                messages = self.get_channel_history(room_id, oldest, latest, count, offset)
            
            if not messages:
                print(f"  No more messages, stopping.")
                break
                
            # Filter messages by date (API might return messages outside range)
            for msg in messages:
                msg_ts = msg.get("ts", "")
                # Only include messages within our date range
                if oldest and msg_ts < oldest:
                    continue
                if latest and msg_ts > latest:
                    continue
                all_messages.append(msg)
            
            print(f"  Total messages after filtering: {len(all_messages)}")
            
            # Stop if we got fewer messages than requested (no more)
            if len(messages) < count:
                print(f"  Got fewer messages than requested ({len(messages)} < {count}), stopping.")
                break
            
            offset += len(messages)
        
        return all_messages
    
    def get_channel_info(self, channel_name):
        """Get channel info by name"""
        params = {"roomName": channel_name}
        result = self._make_request("channels.info", params=params)
        return result.get("channel", {})
    
    def get_group_info(self, group_name):
        """Get group info by name"""
        params = {"roomName": group_name}
        result = self._make_request("groups.info", params=params)
        return result.get("group", {})
    
    def fetch_conversations(self, days=None):
        """Fetch conversations from all configured channels for specified days"""
        days = days or config.DAYS_TO_FETCH
        channels = [ch.strip() for ch in config.CHANNELS if ch.strip()]
        
        if not channels:
            print("No channels configured. Set CHANNELS in .env")
            return []
        
        # Calculate time range
        latest = datetime.now()
        oldest = latest - timedelta(days=days)
        
        oldest_ts = oldest.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        latest_ts = latest.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        
        print(f"Date range: {oldest_ts} to {latest_ts}")
        
        all_conversations = []
        
        for channel_name in channels:
            print(f"\nFetching conversations from #{channel_name}...")
            try:
                # Try as channel first
                try:
                    channel_info = self.get_channel_info(channel_name)
                    room_id = channel_info.get("_id")
                    if not room_id:
                        raise Exception("Channel not found or no permission")
                    print(f"  Found channel with room_id={room_id}")
                    messages = self.get_all_messages(room_id, oldest_ts, latest_ts, is_group=False)
                except Exception as e1:
                    # Try as group
                    print(f"  Not a channel ({e1}), trying as group...")
                    try:
                        group_info = self.get_group_info(channel_name)
                        room_id = group_info.get("_id")
                        if not room_id:
                            raise Exception("Group not found or no permission")
                        print(f"  Found group with room_id={room_id}")
                        messages = self.get_all_messages(room_id, oldest_ts, latest_ts, is_group=True)
                    except Exception as e2:
                        raise Exception(f"Failed as both channel and group. Channel error: {e1}, Group error: {e2}")
                
                conversation_data = {
                    "channel": channel_name,
                    "room_id": room_id,
                    "fetched_at": datetime.now().isoformat(),
                    "date_range": {"oldest": oldest_ts, "latest": latest_ts},
                    "message_count": len(messages),
                    "messages": messages
                }
                
                # Save to file
                filename = self.data_dir / f"{channel_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                with open(filename, "w", encoding="utf-8") as f:
                    json.dump(conversation_data, f, indent=2, ensure_ascii=False)
                
                all_conversations.append(conversation_data)
                print(f"  Saved {len(messages)} messages to {filename}")
                
            except Exception as e:
                print(f"  Error fetching from {channel_name}: {e}")
        
        return all_conversations
    
    def load_conversations(self):
        """Load previously saved conversations from files (most recent per channel)"""
        # Group files by channel and get most recent per channel
        channel_files = {}
        for json_file in self.data_dir.glob("*.json"):
            # Extract channel name from filename (format: channel_YYYYMMDD_HHMMSS.json)
            parts = json_file.stem.split("_")
            if len(parts) >= 2:
                channel = parts[0]
                if channel not in channel_files or json_file.stat().st_mtime > channel_files[channel].stat().st_mtime:
                    channel_files[channel] = json_file
        
        # Load only the most recent file per channel
        conversations = []
        for channel, json_file in channel_files.items():
            with open(json_file, "r", encoding="utf-8") as f:
                conversations.append(json.load(f))
            print(f"  Loaded: {json_file.name}")
        
        return conversations
