import asyncio
import re
import aiohttp
from datetime import datetime
import json
import os
from typing import Dict, List, Optional, Any
from dateutil import parser
import feedparser

class StatusTracker:
    def __init__(self, urls: List[str], interval: int = 60):
        """
        Initialize the StatusTracker.
        
        :param urls: List of status sources (JSON or RSS URLs).
        :param interval: Polling interval in seconds.
        """
        self.urls = urls
        self.interval = interval
        self.last_item_ids: Dict[str, set] = {url: set() for url in urls}
        self.last_component_status: Dict[str, Dict[str, str]] = {url: {} for url in urls}
        self.component_states: Dict[str, str] = {}
        self.component_uptimes: Dict[str, str] = {}
        self.group_mapping = {
            "APIs": ["Chat Completions", "Responses", "Fine-tuning", "Embeddings", "Images", "Batch", "Audio", "Moderations", "Realtime", "Files", "Models", "Usage API"],
            "ChatGPT": ["Conversations", "Compliance API", "Search", "File uploads", "Voice mode", "GPTs", "Deep Research", "Agent", "Codex", "ChatGPT Atlas", "Connectors/Apps", "Conversations in ChatGPT", "Login"],
            "Sora": ["Sora", "Image Generation", "Video generation", "Video viewing", "Feed"]
        }
        # Initialize all mapped components to "Operational" so they show up even if no current events
        for group in self.group_mapping.values():
            for comp in group:
                self.component_states[comp] = "Operational"
        
        self.event_log: List[Dict[str, Any]] = []
        self.max_events = 15
        self.last_updated: Optional[datetime] = None
        self.is_running = False

    async def fetch_status(self, session: aiohttp.ClientSession, url: str) -> Optional[Any]:
        """Fetch the current status from the given URL."""
        try:
            async with session.get(url, timeout=10) as response:
                if response.status == 200:
                    text = await response.text()
                    if url.endswith(".rss") or "rss" in response.headers.get("Content-Type", "").lower():
                        return feedparser.parse(text)
                    if url == "https://status.openai.com/":
                        # Scrape uptime from HTML
                        self._scrape_uptimes(text)
                        return "HTML_PROCESSED"
                    return json.loads(text)
                else:
                    print(f"[{datetime.now()}] Error: Failed to fetch {url}. Status: {response.status}")
        except Exception as e:
            print(f"[{datetime.now()}] Error: Exception while fetching {url}: {e}")
        return None

    def _scrape_uptimes(self, html: str):
        """Simple regex-based scraper for uptime percentages in the incident.io page."""
        # The pattern in the HTML is: <var percentage>99.76</var>% uptime
        # This is nested inside component groups in the Next.js state
        
        # We need to find the component name and the following uptime percentage
        # Looking at the HTML: <h3 class="font-medium text-slate-900 dark:text-slate-100">APIs</h3> ... <var percentage>99.76</var>% uptime
        
        # Let's use a more robust regex that finds names and uptimes in proximity
        # Search for: name</h3> ... <var percentage>X</var>% uptime
        pattern = r'h3[^>]*>(?P<name>[^<]+)</h3>.*?<var percentage>(?P<uptime>[0-9.]+)</var>% uptime'
        matches = re.finditer(pattern, html, re.DOTALL)
        
        found = False
        for match in matches:
            name = match.group("name").strip()
            uptime = match.group("uptime").strip() + "%"
            self.component_uptimes[name] = uptime
            found = True
            
        if not found:
            # Fallback Pattern 1: Look for "uptime":"99.99%" patterns in the Next.js JSON
            uptime_matches = re.finditer(r'"name":"(?P<name>[^"]+)".*?"uptime":"(?P<uptime>[0-9.]+%?)"', html)
            for match in uptime_matches:
                name = match.group("name")
                uptime = match.group("uptime")
                if uptime and "%" in uptime:
                    self.component_uptimes[name] = uptime

    def process_updates(self, url: str, data: Any):
        """Process the fetched data (JSON or RSS) and print updates if any."""
        if isinstance(data, dict) and "page" in data:
            # Handle Statuspage.io JSON
            self._process_json_updates(url, data)
        elif hasattr(data, "entries"):
            # Handle RSS Feed (incident.io)
            self._process_rss_updates(url, data)

    def _process_json_updates(self, url: str, data: dict):
        page_name = data.get("page", {}).get("name", "Unknown Service")
        incidents = data.get("incidents", [])
        for incident in incidents:
            incident_id = incident.get("id")
            if incident_id not in self.last_item_ids[url]:
                self.last_item_ids[url].add(incident_id)
                self.print_incident(page_name, incident)

        self.last_updated = datetime.now()
        components = data.get("components", [])
        for comp in components:
            comp_id = comp.get("id")
            comp_name = comp.get("name")
            current_status = comp.get("status")
            self.component_states[comp_name] = current_status
            prev_status = self.last_component_status[url].get(comp_id)
            if prev_status is not None and prev_status != current_status:
                self.print_status_change(page_name, comp.get("name"), current_status)
            self.last_component_status[url][comp_id] = current_status

    def _process_rss_updates(self, url: str, feed: Any):
        service_name = feed.feed.get("title", "Unknown Service").replace(" Status", "")
        self.last_updated = datetime.now()
        status_pattern = re.compile(r"<li>(.*?)\s*\((.*?)\)</li>")
        
        # Aggregate components from feed (newest entries first)
        for entry in feed.entries:
            content = entry.get("summary", "")
            if "content" in entry:
                content += entry.content[0].value
            
            # Match Component (Status) inside <li> or just text
            matches = status_pattern.findall(content)
            for name, status in matches:
                name_clean = name.strip()
                status_clean = status.strip()
                # Prioritize any non-Operational status
                if name_clean not in self.component_states or status_clean != "Operational":
                    self.component_states[name_clean] = status_clean

        # Handle new incident logging and event_log population
        for entry in reversed(feed.entries): # Oldest to newest in the feed usually
            item_id = entry.get("id") or entry.get("link")
            
            # Format time for UI
            try:
                dt = parser.parse(entry.get("published")) if entry.get("published") else datetime.now()
                # Format as "February 23, 15:14"
                event_time = dt.strftime("%B %d, %H:%M")
            except:
                event_time = datetime.now().strftime("%B %d, %H:%M")

            # Format event for UI
            event = {
                "id": item_id,
                "title": entry.get("title"),
                "time": event_time,
                "link": entry.get("link"),
                "service": service_name
            }
            
            if item_id not in self.last_item_ids[url]:
                self.last_item_ids[url].add(item_id)
                self.print_rss_entry(service_name, entry)
                
            # Keep event_log unique and capped (newest at index 0)
            if not any(e["id"] == item_id for e in self.event_log):
                self.event_log.insert(0, event)
                self.event_log = self.event_log[:self.max_events]

    def print_rss_entry(self, service_name: str, entry: Any):
        """Format and print an RSS entry."""
        title = entry.get("title", "New Update")
        # Simplify the service name if it's "OpenAI Status" -> "OpenAI"
        clean_service = service_name.replace(" Status", "")
        
        # Extract status if present in the summary (common for incident.io)
        summary = entry.get("summary", "")
        status = "Updated"
        if "<b>Status:</b>" in summary:
            status = summary.split("<b>Status:</b>")[1].split("<br/>")[0].strip()
        
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Product: {clean_service} - {title}")
        print(f"Status: {status}")
        print("-" * 40)

    def print_incident(self, service_name: str, incident: dict):
        # ... (Old Statuspage.io printing logic remains similar)
        updates = incident.get("incident_updates", [])
        latest_msg = updates[0].get("body", "No message") if updates else "New incident detected"
        affected_comps = ", ".join([c.get("name") for c in incident.get("components", [])])
        product_str = f"{service_name} - {affected_comps}" if affected_comps else service_name
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Product: {product_str}")
        print(f"Status: {incident.get('status').replace('_', ' ').capitalize()} - {latest_msg}")
        print("-" * 40)

    def print_status_change(self, service_name: str, component_name: str, status: str):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Product: {service_name} - {component_name}")
        print(f"Status: {status.replace('_', ' ').capitalize()}")
        print("-" * 40)

    async def monitor(self):
        """Main monitoring loop."""
        self.is_running = True
        print(f"[{datetime.now()}] Starting OpenAI Status Tracker... Mode: LIVE PRODUCTION")
        
        async with aiohttp.ClientSession() as session:
            # Initial state population
            tasks = [self.fetch_status(session, url) for url in self.urls]
            results = await asyncio.gather(*tasks)
            for url, data in zip(self.urls, results):
                if data:
                    self.populate_initial_state(url, data)
            
            print(f"[{datetime.now()}] Initial state populated. Monitoring active.")

            while self.is_running:
                tasks = [self.fetch_status(session, url) for url in self.urls]
                results = await asyncio.gather(*tasks)
                for url, data in zip(self.urls, results):
                    if data:
                        self.process_updates(url, data)
                await asyncio.sleep(self.interval)

    def populate_initial_state(self, url: str, data: Any):
        """Populate the initial state from the first fetch."""
        self.process_updates(url, data)


if __name__ == "__main__":
    # Standalone console mode: track OpenAI status and print updates to stdout.
    # Usage: python tracker.py
    URLS = [
        "https://status.openai.com/feed.rss",
        "https://status.openai.com/",
    ]
    standalone_tracker = StatusTracker(URLS, interval=30)
    asyncio.run(standalone_tracker.monitor())
