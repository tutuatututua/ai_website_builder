# Free AI Website Designer

> Describe your web app in plain English — get a complete, structured fullstack design back in seconds.

Powered by **LangGraph** + **FastAPI** + **Kimi K2.5**, this tool converts natural-language requirements into a full system design: pages, user journeys, backend API, database schema, project structure, theme, and generated HTML — all in one streaming pass. (You can also use other provider if you want)

---

## Example

### mock website
<!-- Replace with your screenshot: docs/screenshots/ui-overview.png -->
![UI Overview](docs/screenshots/page.png)

### User journey
<!-- Replace with your screenshot: docs/screenshots/pages-tab.png -->
![Pages Tab](docs/screenshots/user_journey.png)

### API
<!-- Replace with your screenshot: docs/screenshots/database-tab.png -->
![Database Tab](docs/screenshots/backend.png)

### LLM Metrics Report
![LLM Metrics](llm_metrics.png)

> **To add your own screenshots:** create a `docs/screenshots/` folder, drop in your PNG files, and update the paths above.

---

## What It Generates

| Tab | Output |
|---|---|
| **Pages** | Page list with wireframe mockups, layout, sections |
| **User Journeys** | Personas, goals, pain points, step-by-step flows |
| **Backend** | API modules, endpoints, auth requirements |
| **Database** | Table definitions with SQL DDL |
| **Structure** | Full project file tree with descriptions |
| **Theme** | Color palette, typography, component library |
| **Files** | Generated HTML/CSS source code |
| **Tests** | Validation checks with pass/fail results |
| **Raw JSON** | Complete design output as JSON |

---

## Quick Start

### Option A — Docker (recommended)

```bash
git clone <repo-url>
cd ai_website_builder

cp .env.example .env
# Edit .env and set your KIMI_API_KEY

docker compose up --build
```

Open `http://localhost:8000` in your browser.

### Option B — Local dev

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://localhost:8000` in your browser.

---

## Usage

### Web UI

1. Open `http://localhost:8000`
2. Type your app description in the input box
3. Click **Generate** — results stream in real time across all tabs
4. For incremental updates, click **Load Session** to reload a previous design, then describe your change

### REST API

**New project:**
```bash
curl -X POST http://localhost:8000/api/v1/design \
  -H "Content-Type: application/json" \
  -d '{
    "user_input": "Build an e-commerce platform with product catalog, cart, checkout, and admin dashboard"
  }'
```

**Incremental update** (pass the previous design back):
```bash
curl -X POST http://localhost:8000/api/v1/design \
  -H "Content-Type: application/json" \
  -d '{
    "user_input": "Add a wishlist page where users can save products",
    "existing_design": { ... }
  }'
```

**List saved sessions:**
```bash
curl http://localhost:8000/api/v1/sessions
```

**Load a session:**
```bash
curl http://localhost:8000/api/v1/sessions/{session_id}
```

---

## How It Works

```
User Input (text)
      │
      ▼
┌─────────────────────────────────────────────┐
│              LangGraph Pipeline              │
│                                             │
│  1. requirement_analyzer                    │
│        │                                    │
│  2. change_analyzer  (new / update / add)   │
│        │                                    │
│  3. context_builder ──────────────────┐     │
│     ├── knowledge_graph               │     │
│     ├── user_journey                  │     │
│     ├── theme                         │     │
│     └── personas              (parallel)   │
│        │ ◄─────────────────────────────┘    │
│  4. ux_ui_designer   (pages + sections)     │
│        │                                    │
│  5. system_architect (API + DB schema)      │
│        │                                    │
│  6. code_generator   (HTML / CSS files)     │
│        │                                    │
│  7. test_suite       (validation checks)    │
│        │                                    │
│  8. fix_loop         (auto-fix, max 3x)     │
│        │                                    │
│     OUTPUT → session.json                   │
└─────────────────────────────────────────────┘
      │
      ▼
WebSocket stream → UI tabs updated live
```

The system **never regenerates the full project on updates** — it produces a minimal diff when you add or modify features.

---

## Project Structure

```
├── app/                        # FastAPI service
│   ├── main.py                 # App entry-point & static file serving
│   ├── config.py               # Settings (pydantic-settings)
│   ├── models/
│   │   ├── design.py           # All Pydantic domain models
│   │   ├── request.py          # API request schema
│   │   └── response.py         # API response schema
│   └── routes/
│       ├── design.py           # REST endpoints
│       └── ws.py               # WebSocket streaming endpoint
├── pipeline/                   # LangGraph pipeline
│   ├── graph.py                # Graph definition & node wiring
│   ├── state.py                # TypedDict pipeline state
│   ├── llm.py                  # LLM client with retry
│   └── nodes/                  # Pipeline node implementations
├── frontend/
│   └── index.html              # Single-page UI (vanilla JS)
├── output/                     # Saved sessions (auto-created)
│   └── {session_id}/
│       ├── session.json        # Full design output
│       └── frontend/pages/     # Generated HTML files
├── docs/
│   └── screenshots/            # README images (add yours here)
├── requirements.txt
├── docker-compose.yml
└── .env.example
```

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `KIMI_API_KEY` | — | **Required.** Kimi / Moonshot API key |
| `LLM_BASE_URL` | `https://api.moonshot.ai/v1` | OpenAI-compatible provider endpoint |
| `LLM_MODEL` | `kimi-k2.5` | Model for design generation |
| `LLM_TEMPERATURE` | `0.2` | Lower = more deterministic output |
| `DEBUG` | `false` | Enable verbose logging |
| `APP_HOST` | `0.0.0.0` | Server bind host |
| `APP_PORT` | `8000` | Server bind port |
| `ALLOWED_ORIGINS` | `localhost:3000,5173` | CORS allowed origins |
| `MAX_FIX_ATTEMPTS` | `3` | Max auto-fix iterations |

---

## LLM Metrics

Track token usage and latency for every LLM call:

```bash
# Generate report from app logs
python plot_llm_metrics.py logs.txt

# Outputs:
#   llm_metrics_report.html  — interactive charts
#   llm_metrics.csv          — raw data per call
```

Optional flags:
```bash
python plot_llm_metrics.py logs.txt --html-output report.html --csv-output report.csv

# Export PNG from CSV
python plot_llm_metrics.py llm_metrics.csv --png-output llm_metrics.png
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI (Python) |
| Pipeline | LangGraph |
| LLM | Kimi K2.5 — Moonshot OpenAI-compatible API |
| Validation | Pydantic v2 |
| Frontend | Vanilla JS / Tailwind CSS (single HTML file) |
| Containerisation | Docker + Docker Compose |
| Generated output | HTML / CSS / SQL |
