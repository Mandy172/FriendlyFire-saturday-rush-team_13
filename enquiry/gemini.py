"""The Gemini client, request counting and retries with model fallback."""
from __future__ import annotations

import random
from time import sleep as _sleep
from typing import Any, Callable, Sequence

from google import genai
from google.genai import types

import config
from enquiry.logs import _log

# Primary model first, then fallbacks. Add fallback model names here later.
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.5-flash"]



# Waits before retry 1, 2 and 3 on the first model (plus a little jitter), by error type. Only 503 is retried:
# a 429 (rate limit) on any model skips straight to the next model, with no wait.
RETRY_WAITS_SECONDS = {
    "unavailable": (1, 2, 4),     # 503 / UNAVAILABLE: short overload, clears quickly
}



MAX_RETRIES = 3



# Fallback models (every model after the first) get one quick retry, then we move on.
FALLBACK_WAITS_SECONDS = (2,)



def _retry_kind(error):
    """'rate_limited' for 429, 'unavailable' for 503 / UNAVAILABLE, None if the error should not be retried."""
    code = getattr(error, "code", None)
    status = str(getattr(error, "status", "") or "")
    if code == 429:
        return "rate_limited"
    if code == 503 or "UNAVAILABLE" in status or "UNAVAILABLE" in str(error):
        return "unavailable"
    return None



class RequestCounter:
    """Counts Gemini HTTP requests for one customer message: every tool-call round trip and every retry.
    `http` is counted by an httpx request hook on the real client; `calls` counts generate_content attempts
    (used only when a client without the hook is passed in, e.g. a test double)."""

    def __init__(self):
        self.http = 0
        self.calls = 0
        self.hooked = False

    def on_request(self, request: Any) -> None:
        """httpx hook: count one HTTP request to the model."""
        self.http += 1

    @property
    def total(self) -> int:
        """Model requests this turn (HTTP requests when hooked, else calls)."""
        return self.http if self.hooked else self.calls



def make_client(counter: RequestCounter, client_args: dict | None = None) -> genai.Client:
    """Gemini client whose every HTTP request is counted. The SDK's own retries are off by default
    (retry_options=None), so each counted request is one real request."""
    args = dict(client_args or {})
    args["event_hooks"] = {"request": [counter.on_request]}
    counter.hooked = True
    return genai.Client(api_key=config.require_secret("GEMINI_API_KEY"), http_options=types.HttpOptions(client_args=args))



def _tools_used(response):
    """Tool names the model called during this message, in order (from the SDK's automatic function calling)."""
    names = []
    for content in getattr(response, "automatic_function_calling_history", None) or []:
        for part in content.parts or []:
            if part.function_call:
                names.append(part.function_call.name)
    return names



def generate_with_retry(client: Any, contents: list, config: Any, models: Sequence[str] | None = None,
                        sleep: Callable[[float], None] = _sleep, counter: RequestCounter | None = None) -> Any:
    """Try each model in order. On 503 / UNAVAILABLE the first model gets up to 3 retries (waits ~1s, 2s, 4s) and
    each fallback model one quick retry (~2s) before moving on. On 429 (rate limit) there is no wait and no retry
    of the same model: go straight to the next one. Returns the response, or None if every model stayed busy.
    Other errors are raised. A retry re-runs the whole exchange, tool calls included, so every tool must be safe
    to repeat: save_enquiry is idempotent per phone + activity + date."""
    for index, model in enumerate(models or MODELS):
        is_primary = index == 0
        retries = MAX_RETRIES if is_primary else len(FALLBACK_WAITS_SECONDS)
        for attempt in range(retries + 1):
            try:
                if counter is not None:
                    counter.calls += 1
                return client.models.generate_content(model=model, contents=contents, config=config)
            except Exception as e:
                kind = _retry_kind(e)
                if kind is None:
                    raise
                _log(f"Gemini {model} attempt {attempt + 1} failed ({kind}): {type(e).__name__}: {e}")
                if kind == "rate_limited":
                    _log(f"Gemini {model}: rate limited; skipping to the next model without waiting")
                    break
                if attempt < retries:
                    wait = RETRY_WAITS_SECONDS[kind][attempt] if is_primary else FALLBACK_WAITS_SECONDS[attempt]
                    sleep(wait + random.uniform(0, 0.3))
        else:
            _log(f"Gemini {model}: still failing after {retries} retries; trying next model if any")
    return None
