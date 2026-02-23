# OpenAI Status Tracker

A scalable, asynchronous Python application designed to track and log service updates from the OpenAI Status Page in real-time.

## 🚀 Overview

This project was built for the Bolna AI Python Backend Developer assignment. It satisfies the requirement for an **event-based, scalable** solution that monitors service degradations or outages without inefficient polling.

## ✨ Key Features

- **Asynchronous Monitoring**: Leverages `asyncio` and `aiohttp` to monitor status pages concurrently, scaling easily to 100+ sources.
- **State-Based Detection**: Automatically detects transitions (e.g., Operational → Degraded) and only logs when an "event" occurs.
- **Hosting Ready**: Includes a FastAPI health-check server to ensure 24/7 uptime on platforms like Render, Railway, or Heroku.
- **Robust Error Handling**: Gracefully handles network timeouts, API errors, and malformed JSON responses.
- **Mock Test Suite**: Includes a simulation environment to verify logic without waiting for a real-world outage.

## 🛠️ Architecture & Design

### Event-Based Detection
Unlike standard polling which logs data regardless of change, this tracker maintains a "state memory." It compares every new API snapshot against its memory and only triggers an alert when a **discrepancy** is found.

### Scalability
By using `asyncio.gather`, the tracker fires all network requests simultaneously. This prevents the "serial bottleneck" and allows the application to monitor hundreds of status pages with minimal resource overhead.

## 📦 Project Structure

```text
├── main.py              # Entry point & FastAPI health-check server
├── tracker.py           # Core tracking and detection logic
├── test_tracker.py      # Simulation/Verification test suite
├── requirements.txt     # Project dependencies
├── Dockerfile           # Container configuration for hosting
└── README.md            # You are here!
```

## ⚙️ Getting Started

### 1. Prerequisites
- Python 3.10+
- Virtual Environment (Recommended)

### 2. Installation
```bash
# Clone the repository and navigate to it
pip install -r requirements.txt
```

### 3. Run the Tracker
```bash
python main.py
```
The script will initialize, populate the current OpenAI state, and then watch for updates silently.

### 3. Run the Tracker
```bash
# Install dependencies
pip install -r requirements.txt

# Run the tracker
python main.py
```
The script will initialize, populate the current OpenAI state, and then watch for updates silently. It will log updates to the console the moment they are detected on the OpenAI status page.

## 🌐 Hosting & Deployment

The project includes a **FastAPI** server on port `8000` for health checks and hosting stability.

### Deploy to Render/Railway
1. Push this repo to GitHub.
2. Link the repo to your hosting platform as a **Web Service**.
3. Use the following start command: `python main.py`.
4. The service will provide a URL (e.g., `https://your-service.onrender.com/`) which serves a health-check page.

### Docker
```bash
docker build -t openai-status-tracker .
docker run -p 8000:8000 openai-status-tracker
```
