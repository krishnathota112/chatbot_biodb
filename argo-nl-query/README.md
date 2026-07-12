# Argo NL Query

Natural-language query pipeline for Indian Ocean BGC-Argo index metadata. Ask questions in English, get structured answers with auto-generated charts.

## What it does

Users ask questions like:

> "Last five years, from INCOIS, the number of floats in Bay of Bengal, and count of other DAC floats"

The pipeline:
1. Parses the question into a structured JSON intent (via local Qwen model on Ollama)
2. Validates the intent against a fixed schema and vocabulary
3. Executes deterministic pandas operations on a cached Argo index
4. Returns a result table + auto-picked chart + follow-up suggestions

**Key design choice:** Everything is answerable from the Argo index (metadata). No raw NetCDF fetching in v1.

## Quick Start

### Prerequisites

- Python 3.11+
- [Ollama](https://ollama.ai) installed and running (`ollama serve`)
- Qwen model pulled: `ollama pull qwen2.5-coder:7b`

### Installation

```bash
cd argo-nl-query
pip install -r requirements.txt
```

### Step 1: Build the index cache

```bash
python data/refresh_index.py
```

This downloads the BGC-Argo index via `argopy` and saves it as a Parquet file in `data/cache/`. Takes a minute or two on first run.

### Step 2: Run the CLI

```bash
python interface/cli.py
```

Type natural-language questions at the `argo>` prompt. Type `help` for examples.

### Step 3 (optional): Run the API server

```bash
uvicorn interface.api:app --reload
```

Then POST to `http://localhost:8000/query`:

```json
{
  "question": "How many INCOIS floats are in Bay of Bengal?"
}
```

## Project Structure

```
argo-nl-query/
  data/
    cache/argo_bgc_index.parquet   # cached index (gitignored, generated)
    refresh_index.py               # scheduled job: re-pull ArgoIndex, save parquet
  core/
    regions.py                     # fixed region bbox lookup
    dacs.py                        # fixed DAC vocabulary
    schema.py                      # intent JSON schema + validators
    executor.py                    # pandas query execution
    charts.py                      # auto-pick + render Plotly chart
    recommend.py                   # follow-up query suggestions
  llm/
    prompt_template.py             # Qwen system prompt with schema + few-shot examples
    parse_intent.py                # calls Ollama, validates output, retries on schema fail
  interface/
    cli.py                         # terminal entrypoint
    api.py                         # FastAPI backend (for web UI)
  tests/
    sample_queries.jsonl           # golden set of queries + expected intents
  requirements.txt
  README.md
```

## Architecture

```
User question → Qwen (local, Ollama) → JSON intent → Validator → Executor (pandas) → Result + Chart
```

- **LLM (Qwen):** Only converts English → structured JSON. Never touches data directly.
- **Validator:** Rejects invalid intents before they reach the executor. Retries with the LLM if needed.
- **Executor:** Pure pandas, deterministic, testable. Operates on the cached Parquet index.
- **Charts:** Rule-based auto-pick (bar / line / map / none) via Plotly.
- **Recommendations:** Template-based, no LLM call — fast and cheap.

## Supported Query Types

| Ingredient | Examples |
|---|---|
| Time window | "last 5 years", "2021–2024", "all time" |
| Spatial region | Bay of Bengal, Arabian Sea, Indian Ocean, Equatorial IO |
| Group-by | DAC, year, month, parameter, data mode |
| Metric | count distinct floats, count profiles, count by parameter |
| Filter | DAC = INCOIS, has_parameter = DOXY |
| Compare | INCOIS vs other DACs |

## Configuration

- **Model:** Change `DEFAULT_MODEL` in `llm/parse_intent.py` (default: `qwen2.5-coder:7b`)
- **Ollama URL:** Change `OLLAMA_BASE_URL` in `llm/parse_intent.py` (default: `localhost:11434`)
- **Index source:** Change `INDEX_FILE` in `data/refresh_index.py` (default: `bgc-b`)
- **Regions:** Edit `core/regions.py` to add/modify bounding boxes

## Open Items

- Exact INCOIS operational bounding box (needs official coordinates)
- Column name verification once real index is loaded (institution vs institution_code)
- v2: `avg_value` metric requiring on-demand `argopy.DataFetcher` calls
- v2: Web UI frontend
