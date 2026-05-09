"""
Probe the working ServiceNow Community RSS feed to understand its structure.
"""
import requests

py_base = "https://www.servicenow.com/community"
SITE_KEY = "cgfwn76974"  # stable Khoros site identifier found in browser

session = requests.Session()
session.headers.update({
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
    "User-Agent": "Mozilla/5.0 (newsletter-bot/1.0)",
})

boards_to_test = ["developer-forum", "feedback-forum", "now-platform-forum"]

for board_id in boards_to_test:
    url = f"{py_base}/s/{SITE_KEY}/rss/board?board.id={board_id}"
    print(f"\n=== Board: {board_id} ===")
    print(f"URL: {url}")
    try:
        r = session.get(url, timeout=20, allow_redirects=True)
        ct = r.headers.get("Content-Type", "")
        print(f"STATUS {r.status_code}  Content-Type: {ct}")
        print(f"Body[:1000]:\n{r.text[:1000]}")
    except Exception as e:
        print(f"ERROR: {e}")

# Also try the Khoros REST API through the /s/<sitekey> path
print("\n\n=== Testing REST API through /s/<sitekey> ===")
api_paths = [
    f"/s/{SITE_KEY}/api/2.0/search?q=SELECT+id,subject,post_time,author.login+FROM+messages+WHERE+board.id+%3D+%27developer-forum%27+AND+depth+%3D+0+LIMIT+3",
    f"/s/{SITE_KEY}/restapi/vc/api/2.0/boards/id/developer-forum",
]
for path in api_paths:
    url = py_base + path
    print(f"\nURL: {url}")
    try:
        r = session.get(url, timeout=20, allow_redirects=True)
        ct = r.headers.get("Content-Type", "")
        print(f"STATUS {r.status_code}  Content-Type: {ct}")
        print(f"Body[:500]: {repr(r.text[:500])}")
    except Exception as e:
        print(f"ERROR: {e}")
