import asyncio
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response
import uvicorn
from contextlib import asynccontextmanager
from tracker import StatusTracker

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
STATUS_PAGES = [
    "https://status.openai.com/feed.rss",
    "https://status.openai.com/",
]
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", 30))

# Pre-load the dashboard HTML template from disk once at startup
DASHBOARD_HTML = Path(__file__).parent / "dashboard.html"

# ---------------------------------------------------------------------------
# Global tracker instance (shared between routes and background task)
# ---------------------------------------------------------------------------
tracker = StatusTracker(STATUS_PAGES, interval=POLL_INTERVAL)

# ---------------------------------------------------------------------------
# Application lifespan: start/stop background tracker
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(tracker.monitor())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

app = FastAPI(lifespan=lifespan)

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def dashboard():
    """Serve the dashboard UI."""
    return DASHBOARD_HTML.read_text(encoding="utf-8")


@app.get("/api/status")
async def get_status():
    """Return current status data as JSON for the frontend to consume."""
    # Determine global status
    states = tracker.component_states.values()
    is_all_operational = all(s.lower() == "operational" for s in states)
    global_status = "All Systems Operational" if is_all_operational else "Partial System Outage"
    if any(s.lower() in {"outage", "major_outage"} for s in states):
        global_status = "Major System Outage"

    # Group components according to tracker's group_mapping
    grouped = {}
    remaining = dict(tracker.component_states)
    for group_name, members in tracker.group_mapping.items():
        grouped[group_name] = {}
        for member in members:
            if member in remaining:
                grouped[group_name][member] = remaining.pop(member)
        grouped[group_name] = dict(sorted(grouped[group_name].items()))

    # Catch any ungrouped components
    if remaining:
        grouped["Other Services"] = dict(sorted(remaining.items()))

    return {
        "global": {"status": global_status},
        "grouped_components": grouped,
        "uptimes": tracker.component_uptimes,
        "events": tracker.event_log,
        "last_updated": (
            tracker.last_updated.strftime("%Y-%m-%d %H:%M:%S")
            if tracker.last_updated else "Just now"
        ),
    }


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
