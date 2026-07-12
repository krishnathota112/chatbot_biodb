"""
api.py — FastAPI backend for Argo NL Query (v2 web UI).

Provides a REST API that the frontend can call.
Start with: uvicorn interface.api:app --reload

Endpoints:
    POST /query     — Submit a natural-language question, get structured result
    GET  /health    — Health check
    GET  /regions   — List available regions
    GET  /dacs      — List available DACs
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Ensure project root is importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from core.charts import pick_chart
from core.dacs import DACS, DAC_SHORT_NAMES
from core.executor import execute, load_index
from core.recommend import recommend
from core.regions import REGIONS, REGION_DISPLAY_NAMES
from core.schema import ValidationError
from llm.parse_intent import parse_intent

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Argo NL Query API",
    description="Natural-language queries over Indian Ocean BGC-Argo index metadata",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten in production
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class QueryRequest(BaseModel):
    question: str
    model: str = "qwen2.5-coder:7b"


class QueryResponse(BaseModel):
    question: str
    intent: dict
    result: list[dict]
    chart_type: str
    recommendations: list[str]
    error: str | None = None


# ---------------------------------------------------------------------------
# State — load index once at startup
# ---------------------------------------------------------------------------

_df = None


def _get_index():
    global _df
    if _df is None:
        try:
            _df = load_index()
        except FileNotFoundError as e:
            raise HTTPException(
                status_code=503,
                detail=str(e),
            )
    return _df


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/regions")
def list_regions():
    """Return available regions with their bounding boxes."""
    return {
        slug: {
            "display_name": REGION_DISPLAY_NAMES.get(slug, slug),
            "lon_min": bbox.lon_min,
            "lon_max": bbox.lon_max,
            "lat_min": bbox.lat_min,
            "lat_max": bbox.lat_max,
        }
        for slug, bbox in REGIONS.items()
    }


@app.get("/dacs")
def list_dacs():
    """Return available DAC codes and names."""
    return {code: DAC_SHORT_NAMES.get(code, code) for code in DACS}


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest):
    """Process a natural-language query and return structured results."""
    df = _get_index()

    # Parse intent
    try:
        intent = parse_intent(req.question, model=req.model)
    except ConnectionError as e:
        raise HTTPException(status_code=503, detail=f"Ollama unavailable: {e}")
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=f"Could not parse query: {e}")

    # Execute
    try:
        result_df = execute(intent, df)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Execution error: {e}")

    # Build response
    chart_type = pick_chart(result_df)
    recs = recommend(intent)

    # Serialize intent to dict
    intent_dict = {
        "time_range": {
            "type": intent.time_range.type.value,
            "value": intent.time_range.value,
            "start": intent.time_range.start,
            "end": intent.time_range.end,
        },
        "region": intent.region,
        "filters": {
            "dac": intent.filters.dac,
            "has_parameter": intent.filters.has_parameter,
        },
        "group_by": intent.group_by,
        "metric": intent.metric,
        "compare": intent.compare,
    }

    return QueryResponse(
        question=req.question,
        intent=intent_dict,
        result=result_df.to_dict(orient="records"),
        chart_type=chart_type,
        recommendations=recs,
    )
