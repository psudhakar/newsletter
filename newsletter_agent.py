"""
newsletter_agent.py
~~~~~~~~~~~~~~~~~~~
Multi-source newsletter generator.

Supported sources (each toggled via .env):
  - Rocket.Chat  (ENABLE_ROCKETCHAT=true)
  - ServiceNow Community (ENABLE_SERVICENOW=true)
  - Viva Engage  (ENABLE_VIVA_ENGAGE=true)  [stub – not yet implemented]

For each source a separate Markdown file is generated per channel/community.
After all sources are processed an HTML index is generated that links every
Markdown file, organized by source and channel/community.
"""

import json
import re
import sys
from datetime import datetime
from io import StringIO
from pathlib import Path

from strands import Agent
from strands.models.ollama import OllamaModel

from config import config

try:
    import tiktoken
    tokenizer = tiktoken.get_encoding("cl100k_base")
except ImportError:
    print("Warning: tiktoken not installed. Using approximate token counting (1 token ≈ 4 chars).")
    tokenizer = None


# ---------------------------------------------------------------------------
# Source labels (displayed in prompts and HTML)
# ---------------------------------------------------------------------------
SOURCE_LABELS = {
    "rocketchat": "Rocket.Chat",
    "servicenow": "ServiceNow Community",
    "viva_engage": "Viva Engage",
}


# ---------------------------------------------------------------------------
# NewsletterAgent
# ---------------------------------------------------------------------------

class NewsletterAgent:
    def __init__(self):
        self.ollama_model = OllamaModel(
            host=config.OLLAMA_HOST,
            model_id=config.OLLAMA_MODEL,
            temperature=0.3,
        )
        self.output_dir = Path(config.OUTPUT_DIR)
        self.output_dir.mkdir(exist_ok=True)

    # ------------------------------------------------------------------
    # Token helpers
    # ------------------------------------------------------------------

    def count_tokens(self, text: str) -> int:
        if tokenizer:
            return len(tokenizer.encode(text))
        return len(text) // 4

    # ------------------------------------------------------------------
    # Prompt building
    # ------------------------------------------------------------------

    def _summarize_messages(self, messages: list) -> str:
        """Format a list of normalised messages into a readable block."""
        lines = []
        sample = messages[-50:] if len(messages) > 50 else messages
        for msg in sample:
            date = str(msg.get("ts", ""))[:10]
            user = msg.get("u", {}).get("username", "unknown")
            text = msg.get("msg", "")[:200]
            subject = msg.get("subject", "")
            thread = " [Thread]" if msg.get("tmid") else ""
            subject_str = f" | Subject: {subject}" if subject else ""
            lines.append(f"- [{date}] @{user}{thread}{subject_str}: {text}")
        return "\n".join(lines)

    def _build_prompt(self, conv: dict) -> str:
        source = conv.get("source", "rocketchat")
        channel = conv.get("channel", "unknown")
        channel_title = conv.get("channel_title", channel)
        messages = conv.get("messages", [])
        source_label = SOURCE_LABELS.get(source, source)

        summary_block = self._summarize_messages(messages)

        channel_display = channel_title if channel_title != channel else f"#{channel}"

        prompt = f"""You are a newsletter generator analyzing {source_label} discussions from the community/channel "{channel_display}".

Analyze the following conversations from the last {config.DAYS_TO_FETCH} days and generate a comprehensive newsletter in Markdown format.

CONVERSATION DATA ({len(messages)} messages):
{summary_block}

Generate a Markdown newsletter with EXACTLY the following structure:

# {source_label} Newsletter - {channel_display} - {datetime.now().strftime('%B %d, %Y')}

## Summary
Brief overview of activity in this channel/community during the period.

## Repeated Issues
List issues that were mentioned multiple times with patterns identified.

## Solutions Found
Document solutions that were discussed and proven to work.

## Unresolved Issues
List issues that were raised but not yet resolved or still need follow-up.

## Active Contributors
Highlight the most active participants in the discussions.

## Threads Summary
Key discussion threads and their outcomes.

## Action Items
List any action items or follow-ups needed.

Make the newsletter informative, well-structured, and actionable. Use Markdown formatting with headers, bullet points, and emphasis where appropriate. Output ONLY the Markdown newsletter, no extra commentary.
"""
        return prompt

    # ------------------------------------------------------------------
    # LLM call
    # ------------------------------------------------------------------

    def _call_llm(self, prompt: str) -> str | None:
        token_count = self.count_tokens(prompt)
        print(f"  Input token count : {token_count}")
        print(f"  Context window    : {config.CONTEXT_WINDOW_LIMIT}")

        if token_count > config.CONTEXT_WINDOW_LIMIT:
            print(f"  ERROR: Tokens ({token_count}) exceed limit ({config.CONTEXT_WINDOW_LIMIT}).")
            print("  Reduce DAYS_TO_FETCH or increase CONTEXT_WINDOW_LIMIT.")
            return None

        agent = Agent(model=self.ollama_model)

        old_stdout = sys.stdout
        sys.stdout = buffer = StringIO()
        try:
            agent(prompt)
        finally:
            captured = buffer.getvalue()
            sys.stdout = old_stdout

        content = captured.strip()

        # Unwrap JSON envelope if needed
        if content.startswith(("[", "{")):
            try:
                parsed = json.loads(content)
                if isinstance(parsed, list) and parsed and "text" in parsed[0]:
                    content = parsed[0]["text"]
                elif isinstance(parsed, dict) and "text" in parsed:
                    content = parsed["text"]
            except Exception:
                pass

        if not content.startswith("#"):
            print(f"  Warning: output doesn't start with '#'. First 200 chars: {content[:200]}")

        return content

    # ------------------------------------------------------------------
    # Generate & save one newsletter
    # ------------------------------------------------------------------

    def generate_newsletter(self, conv: dict) -> str | None:
        prompt = self._build_prompt(conv)
        return self._call_llm(prompt)

    def save_newsletter(self, content: str, filename: str) -> Path:
        filepath = self.output_dir / filename
        with open(filepath, "w", encoding="utf-8") as fh:
            fh.write(content)
        print(f"  Saved: {filepath}")
        return filepath

    # ------------------------------------------------------------------
    # Source loaders
    # ------------------------------------------------------------------

    def _load_rocketchat(self, fetch_new: bool) -> list:
        import rocketchat_client
        rc = rocketchat_client.RocketChatClient()

        if fetch_new:
            print("  Fetching new conversations from Rocket.Chat...")
            rc.fetch_conversations()

        convs = rc.load_conversations()
        if not convs:
            print("  No saved Rocket.Chat conversations. Fetching now...")
            convs = rc.fetch_conversations()

        # Normalise: add source field and channel_title
        for c in convs:
            c.setdefault("source", "rocketchat")
            c.setdefault("channel_title", c.get("channel", ""))
        return convs

    def _load_servicenow(self, fetch_new: bool) -> list:
        import servicenow_client
        sn = servicenow_client.ServiceNowClient()

        if fetch_new:
            print("  Fetching new posts from ServiceNow Community...")
            sn.fetch_conversations()

        convs = sn.load_conversations()
        if not convs:
            print("  No saved ServiceNow conversations. Fetching now...")
            convs = sn.fetch_conversations()

        for c in convs:
            c.setdefault("source", "servicenow")
        return convs

    def _load_viva_engage(self, fetch_new: bool) -> list:
        import viva_engage_client
        ve = viva_engage_client.VivaEngageClient()

        if fetch_new:
            print("  Fetching new posts from Viva Engage...")
            ve.fetch_conversations()

        convs = ve.load_conversations()
        if not convs:
            print("  No saved Viva Engage conversations. Fetching now...")
            convs = ve.fetch_conversations()

        for c in convs:
            c.setdefault("source", "viva_engage")
        return convs

    # ------------------------------------------------------------------
    # HTML aggregator
    # ------------------------------------------------------------------

    def generate_html_index(self, saved_files: list[dict]) -> Path:
        """
        Generate an HTML page that embeds all newsletter Markdown files
        and provides a navigation sidebar organised by source and channel.

        *saved_files* is a list of dicts:
            {"source": str, "channel": str, "channel_title": str, "path": Path}
        """
        # Group by source
        by_source: dict[str, list] = {}
        for entry in saved_files:
            by_source.setdefault(entry["source"], []).append(entry)

        # Build sidebar nav HTML
        nav_items = []
        section_divs = []

        for source, entries in by_source.items():
            source_label = SOURCE_LABELS.get(source, source)
            nav_items.append(
                f'<li class="nav-source"><span class="source-label">{source_label}</span><ul>'
            )

            for entry in entries:
                section_id = _slug(f"{source}-{entry['channel']}")
                title = entry.get("channel_title") or entry["channel"]
                nav_items.append(
                    f'<li><a href="#{section_id}" class="nav-link" data-section="{section_id}">'
                    f'{title}</a></li>'
                )

                # Read markdown and convert to HTML
                md_path: Path = entry["path"]
                try:
                    md_text = md_path.read_text(encoding="utf-8")
                    md_html = _md_to_html(md_text)
                except Exception as exc:
                    md_html = f"<p><em>Could not load newsletter: {exc}</em></p>"

                section_divs.append(f"""
        <section id="{section_id}" class="newsletter-section hidden">
          <div class="section-badge">{source_label}</div>
          <div class="md-content">{md_html}</div>
          <div class="section-footer">
            <a href="{md_path.name}" download class="dl-btn">⬇ Download Markdown</a>
          </div>
        </section>""")

            nav_items.append("</ul></li>")

        nav_html = "\n".join(nav_items)
        sections_html = "\n".join(section_divs)

        # First section to show by default
        default_id = _slug(f"{saved_files[0]['source']}-{saved_files[0]['channel']}") if saved_files else ""

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>Community Newsletter — {datetime.now().strftime('%B %d, %Y')}</title>
  <style>
    /* ---- Reset & base ---- */
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      font-family: 'Segoe UI', system-ui, sans-serif;
      background: #0f1117;
      color: #e2e8f0;
      display: flex;
      min-height: 100vh;
    }}

    /* ---- Sidebar ---- */
    #sidebar {{
      width: 270px;
      min-width: 200px;
      background: #161b27;
      border-right: 1px solid #2d3748;
      display: flex;
      flex-direction: column;
      position: fixed;
      top: 0; left: 0;
      height: 100vh;
      overflow-y: auto;
      z-index: 100;
    }}
    .sidebar-header {{
      padding: 24px 20px 16px;
      background: linear-gradient(135deg, #1a237e 0%, #6a1b9a 100%);
      flex-shrink: 0;
    }}
    .sidebar-header h1 {{
      font-size: 1.05rem;
      font-weight: 700;
      color: #fff;
      line-height: 1.3;
    }}
    .sidebar-header .date {{
      font-size: 0.75rem;
      color: #b39ddb;
      margin-top: 4px;
    }}
    nav ul {{ list-style: none; padding: 8px 0; }}
    .nav-source {{ padding: 14px 16px 4px; }}
    .source-label {{
      font-size: 0.65rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.1em;
      color: #7986cb;
    }}
    .nav-source > ul {{ padding-left: 0; }}
    .nav-link {{
      display: block;
      padding: 8px 16px;
      color: #94a3b8;
      text-decoration: none;
      border-radius: 6px;
      margin: 2px 8px;
      font-size: 0.88rem;
      transition: background 0.15s, color 0.15s;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .nav-link:hover {{ background: #1e2a3a; color: #e2e8f0; }}
    .nav-link.active {{ background: linear-gradient(90deg,#1a237e,#6a1b9a); color: #fff; font-weight: 600; }}

    /* ---- Main content ---- */
    #main {{
      margin-left: 270px;
      flex: 1;
      padding: 40px 48px;
      max-width: 960px;
    }}
    .newsletter-section {{ display: none; animation: fadeIn 0.3s ease; }}
    .newsletter-section.active {{ display: block; }}
    .newsletter-section.hidden {{ display: none; }}

    @keyframes fadeIn {{ from {{ opacity:0; transform:translateY(8px); }} to {{ opacity:1; transform:translateY(0); }} }}

    .section-badge {{
      display: inline-block;
      background: linear-gradient(90deg,#1a237e,#6a1b9a);
      color: #fff;
      font-size: 0.7rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      padding: 4px 12px;
      border-radius: 20px;
      margin-bottom: 20px;
    }}

    /* ---- Markdown rendering ---- */
    .md-content h1 {{ font-size: 1.7rem; font-weight: 800; color: #e2e8f0; margin-bottom: 6px; }}
    .md-content h2 {{
      font-size: 1.15rem; font-weight: 700; color: #7986cb;
      border-bottom: 1px solid #2d3748; padding-bottom: 6px;
      margin: 28px 0 12px;
    }}
    .md-content h3 {{ font-size: 1rem; font-weight: 600; color: #90caf9; margin: 18px 0 8px; }}
    .md-content p {{ line-height: 1.75; margin-bottom: 12px; color: #cbd5e1; }}
    .md-content ul, .md-content ol {{ padding-left: 1.4em; margin-bottom: 14px; }}
    .md-content li {{ margin-bottom: 6px; line-height: 1.65; color: #cbd5e1; }}
    .md-content strong {{ color: #e2e8f0; }}
    .md-content em {{ color: #b0bec5; }}
    .md-content code {{
      background: #1e293b; border: 1px solid #334155;
      border-radius: 4px; padding: 2px 6px;
      font-family: 'Cascadia Code','Fira Code',monospace;
      font-size: 0.85em; color: #7dd3fc;
    }}
    .md-content pre {{
      background: #1e293b; border: 1px solid #334155;
      border-radius: 8px; padding: 16px;
      overflow-x: auto; margin-bottom: 16px;
    }}
    .md-content pre code {{ background: none; border: none; padding: 0; }}
    .md-content blockquote {{
      border-left: 3px solid #6a1b9a; margin: 0 0 14px;
      padding: 8px 16px; background: #161b27; border-radius: 0 6px 6px 0;
    }}
    .md-content hr {{ border: none; border-top: 1px solid #2d3748; margin: 24px 0; }}

    /* ---- Footer ---- */
    .section-footer {{ margin-top: 32px; padding-top: 16px; border-top: 1px solid #2d3748; }}
    .dl-btn {{
      display: inline-block;
      padding: 8px 18px;
      background: linear-gradient(90deg,#1a237e,#6a1b9a);
      color: #fff; text-decoration: none;
      border-radius: 6px; font-size: 0.82rem; font-weight: 600;
      transition: opacity 0.15s;
    }}
    .dl-btn:hover {{ opacity: 0.85; }}

    /* ---- Empty state ---- */
    #empty-state {{
      text-align: center; padding: 80px 20px; color: #475569;
    }}
    #empty-state h2 {{ font-size: 1.3rem; margin-bottom: 8px; }}

    /* ---- Responsive ---- */
    @media (max-width: 768px) {{
      #sidebar {{ width: 220px; }}
      #main {{ margin-left: 220px; padding: 24px 20px; }}
    }}
  </style>
</head>
<body>

<aside id="sidebar">
  <div class="sidebar-header">
    <h1>📰 Community<br>Newsletter</h1>
    <div class="date">{datetime.now().strftime('%B %d, %Y')}</div>
  </div>
  <nav>
    <ul>
      {nav_html}
    </ul>
  </nav>
</aside>

<main id="main">
  <div id="empty-state">
    <h2>Select a channel from the sidebar</h2>
    <p>Choose a source and channel/community to read its newsletter.</p>
  </div>
  {sections_html}
</main>

<script>
  const defaultId = "{default_id}";
  const links = document.querySelectorAll('.nav-link');
  const sections = document.querySelectorAll('.newsletter-section');
  const empty = document.getElementById('empty-state');

  function showSection(id) {{
    sections.forEach(s => s.classList.remove('active'));
    links.forEach(l => l.classList.remove('active'));
    const target = document.getElementById(id);
    if (target) {{
      target.classList.add('active');
      empty.style.display = 'none';
    }}
    const link = document.querySelector('[data-section="' + id + '"]');
    if (link) link.classList.add('active');
    history.replaceState(null, '', '#' + id);
  }}

  links.forEach(link => {{
    link.addEventListener('click', e => {{
      e.preventDefault();
      showSection(link.dataset.section);
    }});
  }});

  // Show section from URL hash or default
  const hash = location.hash.replace('#', '');
  if (hash && document.getElementById(hash)) {{
    showSection(hash);
  }} else if (defaultId) {{
    showSection(defaultId);
  }}
</script>
</body>
</html>
"""
        out_path = self.output_dir / f"newsletter_index_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        out_path.write_text(html, encoding="utf-8")
        print(f"\n  HTML index saved: {out_path}")
        return out_path

    # ------------------------------------------------------------------
    # Main pipeline
    # ------------------------------------------------------------------

    def run(self, fetch_new: bool = False):
        print("=" * 60)
        print("Multi-Source Newsletter Generator")
        print("=" * 60)
        print(f"  Rocket.Chat  : {'enabled' if config.ENABLE_ROCKETCHAT else 'disabled'}")
        print(f"  ServiceNow   : {'enabled' if config.ENABLE_SERVICENOW else 'disabled'}")
        print(f"  Viva Engage  : {'enabled' if config.ENABLE_VIVA_ENGAGE else 'disabled'}")
        print()

        all_convs: list[dict] = []

        if config.ENABLE_ROCKETCHAT:
            print("[Rocket.Chat] Loading conversations...")
            try:
                convs = self._load_rocketchat(fetch_new)
                print(f"  Found {len(convs)} Rocket.Chat channel(s).")
                all_convs.extend(convs)
            except Exception as exc:
                print(f"  Rocket.Chat error: {exc}")

        if config.ENABLE_SERVICENOW:
            print("[ServiceNow] Loading conversations...")
            try:
                convs = self._load_servicenow(fetch_new)
                print(f"  Found {len(convs)} ServiceNow community/board(s).")
                all_convs.extend(convs)
            except Exception as exc:
                print(f"  ServiceNow error: {exc}")

        if config.ENABLE_VIVA_ENGAGE:
            print("[Viva Engage] Loading conversations...")
            try:
                convs = self._load_viva_engage(fetch_new)
                print(f"  Found {len(convs)} Viva Engage community/communities.")
                all_convs.extend(convs)
            except Exception as exc:
                print(f"  Viva Engage error: {exc}")

        if not all_convs:
            print("\nNo conversations found across any enabled source. Check your configuration.")
            return []

        print(f"\nTotal channels/communities to process: {len(all_convs)}")
        print("\n--- Generating Newsletters ---")

        saved_files: list[dict] = []

        for conv in all_convs:
            source = conv.get("source", "rocketchat")
            channel = conv.get("channel", "unknown")
            title = conv.get("channel_title", channel)
            print(f"\n  [{SOURCE_LABELS.get(source, source)}] Processing: {title}")

            newsletter_content = self.generate_newsletter(conv)

            if newsletter_content:
                safe_channel = channel.replace("/", "_").replace(" ", "_")
                filename = (
                    f"newsletter_{source}_{safe_channel}"
                    f"_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
                )
                filepath = self.save_newsletter(newsletter_content, filename)
                saved_files.append({
                    "source": source,
                    "channel": channel,
                    "channel_title": title,
                    "path": filepath,
                })
            else:
                print(f"  Failed to generate newsletter for {title}")

        print("\n--- Generating HTML Index ---")
        if saved_files:
            html_path = self.generate_html_index(saved_files)
        else:
            print("  No newsletters to index.")
            html_path = None

        print("\n" + "=" * 60)
        print(f"Done! Generated {len(saved_files)} newsletter(s).")
        if html_path:
            print(f"HTML index : {html_path}")
        print("=" * 60)

        return saved_files


# ---------------------------------------------------------------------------
# Utility: minimal Markdown → HTML converter (stdlib only)
# ---------------------------------------------------------------------------

def _slug(text: str) -> str:
    """Create a URL-safe slug from *text*."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def _md_to_html(md: str) -> str:
    """
    Lightweight Markdown → HTML converter using only the stdlib.
    Handles: headings, bold, italic, code, blockquote, hr, ul, ol, paragraphs.
    """
    lines = md.split("\n")
    html_parts = []
    in_ul = False
    in_ol = False
    in_pre = False
    pre_buf = []

    def close_list():
        nonlocal in_ul, in_ol
        if in_ul:
            html_parts.append("</ul>")
            in_ul = False
        if in_ol:
            html_parts.append("</ol>")
            in_ol = False

    def inline(text: str) -> str:
        # Code spans
        text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
        # Bold
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"__(.+?)__", r"<strong>\1</strong>", text)
        # Italic
        text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
        text = re.sub(r"_(.+?)_", r"<em>\1</em>", text)
        # Links
        text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2" target="_blank">\1</a>', text)
        return text

    for line in lines:
        # Fenced code block
        if line.startswith("```"):
            if not in_pre:
                close_list()
                in_pre = True
                pre_buf = []
            else:
                html_parts.append("<pre><code>" + "\n".join(pre_buf) + "</code></pre>")
                in_pre = False
            continue
        if in_pre:
            pre_buf.append(line)
            continue

        # HR
        if re.match(r"^[-*_]{3,}$", line.strip()):
            close_list()
            html_parts.append("<hr/>")
            continue

        # Headings
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            close_list()
            level = len(m.group(1))
            html_parts.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            continue

        # Blockquote
        if line.startswith("> "):
            close_list()
            html_parts.append(f"<blockquote>{inline(line[2:])}</blockquote>")
            continue

        # Unordered list
        m = re.match(r"^[-*+]\s+(.*)", line)
        if m:
            if in_ol:
                html_parts.append("</ol>")
                in_ol = False
            if not in_ul:
                html_parts.append("<ul>")
                in_ul = True
            html_parts.append(f"<li>{inline(m.group(1))}</li>")
            continue

        # Ordered list
        m = re.match(r"^\d+\.\s+(.*)", line)
        if m:
            if in_ul:
                html_parts.append("</ul>")
                in_ul = False
            if not in_ol:
                html_parts.append("<ol>")
                in_ol = True
            html_parts.append(f"<li>{inline(m.group(1))}</li>")
            continue

        # Empty line
        if not line.strip():
            close_list()
            html_parts.append("")
            continue

        # Paragraph
        close_list()
        html_parts.append(f"<p>{inline(line)}</p>")

    close_list()
    return "\n".join(html_parts)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate newsletters from Rocket.Chat, ServiceNow, and Viva Engage"
    )
    parser.add_argument(
        "--fetch-new", action="store_true",
        help="Re-fetch conversations from all enabled sources (ignores local cache)"
    )
    parser.add_argument(
        "--config", help="Path to .env file", default=".env"
    )
    args = parser.parse_args()

    agent = NewsletterAgent()
    agent.run(fetch_new=args.fetch_new)


if __name__ == "__main__":
    main()
