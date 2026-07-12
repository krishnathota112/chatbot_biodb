"""
parse_intent.py — Call local Qwen via Ollama, validate JSON output, retry on failure.

This is the bridge between natural language and the deterministic executor.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import requests

from core.schema import Intent, ValidationError, validate_intent
from llm.prompt_template import build_messages

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5-coder:7b"
MAX_RETRIES = 3
TEMPERATURE = 0.1  # Low temp for deterministic structured output


# ---------------------------------------------------------------------------
# Ollama API call
# ---------------------------------------------------------------------------


def _call_ollama(
    messages: list[dict[str, str]],
    model: str = DEFAULT_MODEL,
    temperature: float = TEMPERATURE,
) -> str:
    """Send a chat completion request to the local Ollama instance.

    Returns the raw text response from the model.
    Raises ConnectionError if Ollama is unreachable.
    """
    url = f"{OLLAMA_BASE_URL}/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": temperature,
        },
    }

    try:
        resp = requests.post(url, json=payload, timeout=60)
        resp.raise_for_status()
    except requests.ConnectionError:
        raise ConnectionError(
            f"Cannot reach Ollama at {OLLAMA_BASE_URL}. "
            "Is Ollama running? Start it with: ollama serve"
        )
    except requests.HTTPError as e:
        raise RuntimeError(f"Ollama API error: {e} — {resp.text}")

    data = resp.json()
    return data.get("message", {}).get("content", "")


# ---------------------------------------------------------------------------
# JSON extraction
# ---------------------------------------------------------------------------


def _extract_json(raw_text: str) -> dict[str, Any]:
    """Extract a JSON object from the model's raw text output.

    Handles cases where the model wraps JSON in markdown code fences
    or adds extra text around it.
    """
    # Try direct parse first
    text = raw_text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try extracting from markdown code block
    match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Try finding first { ... } block
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Could not extract valid JSON from model output:\n{text[:500]}")


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def parse_intent(
    user_query: str,
    model: str = DEFAULT_MODEL,
    max_retries: int = MAX_RETRIES,
) -> Intent:
    """Convert a natural-language query to a validated Intent.

    Calls Ollama with the Qwen model, validates the JSON output,
    and retries up to max_retries times if validation fails
    (feeding the error back to the model).

    Parameters
    ----------
    user_query : str
        The user's natural-language question.
    model : str
        Ollama model name.
    max_retries : int
        Number of retry attempts on validation failure.

    Returns
    -------
    Intent
        A validated Intent object ready for the executor.

    Raises
    ------
    ConnectionError
        If Ollama is not running.
    RuntimeError
        If all retries are exhausted without a valid intent.
    """
    messages = build_messages(user_query)
    last_error = None

    for attempt in range(1, max_retries + 1):
        logger.info("Attempt %d/%d — calling Ollama (%s)", attempt, max_retries, model)

        raw_response = _call_ollama(messages, model=model)
        logger.debug("Raw model output: %s", raw_response[:300])

        try:
            raw_json = _extract_json(raw_response)
            intent = validate_intent(raw_json)
            logger.info("Intent parsed successfully on attempt %d", attempt)
            return intent

        except (ValueError, ValidationError) as e:
            last_error = str(e)
            logger.warning("Attempt %d failed: %s", attempt, last_error)

            # Feed error back to model for retry
            messages.append({"role": "assistant", "content": raw_response})
            messages.append({
                "role": "user",
                "content": (
                    f"Your JSON output had errors:\n{last_error}\n\n"
                    "Please fix the JSON and output ONLY the corrected JSON object."
                ),
            })

    raise RuntimeError(
        f"Failed to parse valid intent after {max_retries} attempts. "
        f"Last error: {last_error}"
    )
