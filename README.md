# AI Website Design System

Automated fullstack web-application **design generator** powered by LangGraph + FastAPI.  
Converts natural-language requirements into a structured system design with incremental diff support.

## Architecture Overview

```
POST /api/v1/design
        │
        ▼
┌─────────────────────────────────────────────────────────────────┐
│                    LangGraph Pipeline                           │
│                                                                 │
│  requirement_analyzer → change_detector → impact_analyzer       │
│                                               │                 │
│                         ┌─────────────────────┼──────────┐      │
│                         ▼                     ▼          ▼      │
│                  theme_designer    journey_mapper   graph_builder│
│                         │                     │          │      │
│                         └─────────────────────┼──────────┘      │
│                                               ▼                 │
│                                        ux_ui_designer           │
│                                               │                 │
│                                       system_architect          │
│                                          │         │            │
│                                   api_designer  db_designer     │
│                                          │         │            │
│                                  data_dependency_mapper         │
│                                          │                      │
│                                  integration_planner            │
│                                          │                      │
│                                      diff_planner               │
│                                          │                      │
│                            test_planner → test_gen → test_val   │
│                                          │                      │
│                                      validator ←── fix_loop     │
│                                          │                      │
│                                       OUTPUT                    │
└─────────────────────────────────────────────────────────────────┘
```

## Quick Start

### 1. Clone & configure

```bash
cp .env.example .env
# Edit .env - set KIMI_API_KEY
```

### 2. Run with Docker

```bash
docker compose up --build
```

### 3. Run locally (dev)

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### 4. Call the API

```bash
curl -X POST http://localhost:8000/api/v1/design \
  -H "Content-Type: application/json" \
  -d '{
    "user_input": "Build an e-commerce platform with product catalog, shopping cart, checkout, and user accounts"
  }'
```

For **incremental updates** pass the previous design:

```bash
curl -X POST http://localhost:8000/api/v1/design \
  -H "Content-Type: application/json" \
  -d '{
    "user_input": "Add a wishlist page where users can save products for later",
    "existing_design": { ... }
  }'
```

## Project Structure

```
├── app/                        # FastAPI service
│   ├── main.py                 # Application entry-point
│   ├── config.py               # Settings via pydantic-settings
│   ├── models/
│   │   ├── design.py           # All Pydantic domain models
│   │   ├── request.py          # API request schema
│   │   └── response.py         # API response schema
│   ├── routes/
│   │   └── design.py           # POST /api/v1/design
│   └── services/
│       └── design_service.py   # Pipeline orchestrator
├── pipeline/                   # LangGraph pipeline
│   ├── graph.py                # Graph definition & compilation
│   ├── state.py                # TypedDict state schema
│   ├── llm.py                  # LLM helper with retry
│   └── nodes/                  # 18 pipeline nodes
│       ├── requirement_analyzer.py
│       ├── change_detector.py
│       ├── impact_analyzer.py
│       ├── theme_designer.py
│       ├── user_journey_mapper.py
│       ├── knowledge_graph_builder.py
│       ├── ux_ui_designer.py
│       ├── system_architect.py
│       ├── api_designer.py
│       ├── database_designer.py
│       ├── data_dependency_mapper.py
│       ├── integration_planner.py
│       ├── diff_planner.py
│       ├── test_planner.py
│       ├── test_generator.py
│       ├── test_validator.py
│       ├── fix_loop.py
│       └── validator.py
├── prompts/
│   └── templates.py            # All LLM prompt templates
├── docker/
│   ├── Dockerfile              # Multi-stage build
│   └── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Context Layers

The system generates and maintains **three structured context layers**:

| Layer | Scope | Purpose |
|---|---|---|
| **Theme** | Global (all pages) | Style, colours, typography, layout, component library |
| **User Journey** | Per-persona | User flows, personas, step-by-step page interactions |
| **Knowledge Graph** | Global | Business entities, fields, relationships → drives DB schema |

## Change Workflow

| Change Type | Behaviour |
|---|---|
| `new_project` | Full generation of all layers |
| `add_page` | Generates only new page + minimal context updates |
| `update_page` | Modifies affected page + cascading updates |
| `delete_page` | Removes page + cleans up references |
| `add_feature` | Adds feature across affected layers |
| `update_feature` | Updates feature with minimal diff |

The system **never regenerates the full project** on updates — it produces a minimal **diff** output.

## Design Output Schema

```
GET /api/v1/design/schema
```

Returns the JSON Schema of the full design output for documentation and validation.

## Key Design Decisions

- **`app/`** instead of `fastapi/` to avoid Python import conflicts with the `fastapi` package
- **Pydantic v2** for strict data validation with JSON Schema export
- **Structured LLM output** via OpenAI-compatible JSON mode for reliable parsing
- **Tenacity** retry with exponential back-off on transient LLM failures
- **LangGraph fan-out/fan-in** for parallel context-layer generation
- **Max 3 fix-loop iterations** to prevent infinite validation cycles
- **MemorySaver** checkpointer for pipeline state persistence
- **Multi-stage Docker build** for smaller production images
- **Non-root Docker user** for security
- **structlog** for structured JSON logging in production

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `KIMI_API_KEY` | — | Required Kimi / Moonshot API key |
| `LLM_BASE_URL` | `https://api.moonshot.ai/v1` | OpenAI-compatible provider endpoint |
| `LLM_MODEL` | `kimi-k2.5` | Model to use for design generation |
| `LLM_TEMPERATURE` | `0.2` | LLM temperature (lower = more deterministic) |
| `DEBUG` | `false` | Enable debug logging |
| `APP_HOST` | `0.0.0.0` | Server bind host |
| `APP_PORT` | `8000` | Server bind port |
| `ALLOWED_ORIGINS` | `localhost:3000,5173` | CORS allowed origins |
| `MAX_FIX_ATTEMPTS` | `3` | Max fix-loop iterations |

## Tech Stack

| Component | Technology |
|---|---|
| API Layer | FastAPI (Python) |
| Pipeline | LangGraph |
| LLM | Kimi K2.5 via Moonshot OpenAI-compatible API |
| Validation | Pydantic v2 |
| Containerisation | Docker + Docker Compose |
| **Designed Output** | React (frontend) + Node.js (backend) |

## LLM Log Metrics Report

Use the helper script below to extract LLM input tokens, output tokens, and elapsed time from `logs.txt`, then render a report where the x-axis is the chronological LLM call index.

```bash
python plot_llm_metrics.py logs.txt
```

It writes:

- `llm_metrics_report.html` - graph report with token and duration charts
- `llm_metrics.csv` - extracted raw metrics for each `llm_invoke_done` event

Optional arguments:

```bash
python plot_llm_metrics.py logs.txt --html-output report.html --csv-output report.csv
```

Export a PNG from the generated CSV:

```bash
python plot_llm_metrics.py llm_metrics.csv --png-output llm_metrics.png
```

You can also generate HTML and PNG together from the CSV source:

```bash
python plot_llm_metrics.py llm_metrics.csv --html-output report.html --png-output report.png
```
#   a i _ w e b s i t e _ b u i l d e r 
 
 