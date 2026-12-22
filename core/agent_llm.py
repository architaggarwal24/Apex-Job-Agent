# core/agent_llm.py
"""
core/agent_llm.py — the AI model the BROWSER AGENT thinks with. Its calls go
through the RunnerHub (applier/runner_hub.py llm), which keeps each task within its
budget and hands them here; browser-use itself never sees the saved key.

    agent_config(db)        the provider + model the agent uses: Settings → AI model →
                            Browser agent (agent_llm_provider / agent_llm_model), else the
                            active provider and its model
    capabilities(model)     can it see pages, and is it good enough to fill forms?
                            {"vision": True | False | None, "agent": good | ok | no | unknown}
                            - from RULES, a list the Settings screen evaluates too
    clean_request(body)     an OpenAI chat-completions request, checked and cut down to
                            what is forwarded (no remote image URLs, no streaming, no tools)
    forward(cfg, req)       send it to the provider's OpenAI-compatible endpoint with the
                            saved key and the agent's model; an OpenAI-shaped answer back
    cost(cfg, usage)        an estimate in US dollars, for the per-application cap
    test_agent(cfg)         the "Test agent" button: one screenshot of a small form, one
                            answer in a fixed JSON shape - can it read the page and answer
                            in the agent's format?

WHY OPENAI-SHAPED. browser-use (the agent, in the app's browser worker) speaks the OpenAI chat
completions format through any base_url. Every provider here has an endpoint in that
format - OpenAI-compatible ones natively, Anthropic and Gemini through their official
compatibility endpoints - so this file only checks, swaps in the key and the model,
and passes it on. Models that do not take OpenAI's strict json_schema response_format
get the schema in the system prompt instead, and their answer is cut to the JSON.

The key never leaves this file's process: it is not in a reply, an error or a log
(errors pass through core.llm.friendly_llm_error, which redacts it).
"""

import base64
import json
import re
import time

# ── what a model can do ───────────────────────────────────────────

# (pattern searched in the model id, case-insensitive; vision; agent). First match wins.
# Plain regex that means the same in Python and JavaScript (the Settings screen runs it too).
RULES = [
    [r"llava|moondream|minicpm-v|bakllava", True, "no"],
    [r"gpt-4o-mini|gpt-4\.1-(mini|nano)|gpt-5(\.\d+)?-nano", True, "ok"],
    [r"gpt-5|gpt-4\.1|gpt-4o|(^|[^a-z0-9])o3($|[^a-z0-9])|o4-mini", True, "good"],
    [r"claude-[a-z0-9.-]*(3-5|3-7|3\.5|3\.7|sonnet|opus|haiku|fable|mythos)", True, "good"],
    [r"gemini-[a-z0-9.-]*flash-lite", True, "ok"],
    [r"gemini-(1\.5|2|3)", True, "good"],
    [r"grok-(4|2-vision)", True, "good"],
    [r"qwen[0-9.]*-?vl|qwen3-vl|qwen2\.5-vl", True, "ok"],
    [r"llama-?4", True, "ok"],
    [r"pixtral|mistral-(medium|large)-3|mistral-small-3\.[12]", True, "ok"],
    [r"gemma-?3", True, "ok"],
    [r"kimi-(k2\.5|vl)", True, "ok"],
    [r"glm-[0-9.]+v", True, "ok"],
    [r"deepseek|qwen|llama|mixtral|mistral|phi-|gpt-oss|glm|kimi|minimax|nemotron|command-r|(^|/)yi-", False, "no"],
]

AGENT_WORDS = {
    "good":    "Sees pages: good for the browser agent",
    "ok":      "Sees pages: can drive the browser agent, may miss things on long forms",
    "no_text": "Text only: it cannot see pages, so it cannot drive the browser agent",
    "no_weak": "Sees pages, but too small to fill forms reliably",
    "unknown": "Not on the known list: press Test agent to check",
}


def capabilities(model: str) -> dict:
    """{"vision", "agent", "words"} for a model id, from RULES."""
    m = str(model or "")
    for pattern, vision, agent in RULES:
        if re.search(pattern, m, re.I):
            words = AGENT_WORDS["no_weak" if agent == "no" and vision else "no_text" if agent == "no" else agent]
            return {"vision": vision, "agent": agent, "words": words}
    return {"vision": None, "agent": "unknown", "words": AGENT_WORDS["unknown"]}


# ── which provider and model ──────────────────────────────────────

PROVIDER_KEY, MODEL_KEY, CAP_KEY = "agent_llm_provider", "agent_llm_model", "agent_cost_cap_usd"
TEST_KEY = "agent_test_result"                      # written by the server only (Test agent)
DEFAULT_CAP = 0.25
CAP_RANGE = (0.01, 5.0)

ANTHROPIC_OPENAI_BASE = "https://api.anthropic.com/v1"
GEMINI_OPENAI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"


def agent_config(db) -> dict:
    """The config (core.llm / SettingsDB.llm_config shape) the agent uses."""
    pid = str(db.read(PROVIDER_KEY, "") or "").strip().lower()
    if pid and not db.known_provider(pid):
        pid = ""
    cfg = dict(db.llm_config(pid or None))
    model = str(db.read(MODEL_KEY, "") or "").strip()
    if model:
        cfg["model"] = model
    return cfg


def clean_cap(value) -> str:
    try:
        v = float(str(value).strip())
    except ValueError:
        v = -1.0
    if not CAP_RANGE[0] <= v <= CAP_RANGE[1]:
        raise ValueError(f"{CAP_KEY} must be between {CAP_RANGE[0]} and {CAP_RANGE[1]} US dollars")
    return f"{v:g}"


def cap(db) -> float:
    try:
        return float(clean_cap(db.read(CAP_KEY, str(DEFAULT_CAP))))
    except ValueError:
        return DEFAULT_CAP


def openai_base(cfg: dict) -> str:
    t = cfg.get("type")
    if t == "anthropic":
        return ANTHROPIC_OPENAI_BASE
    if t == "gemini":
        return GEMINI_OPENAI_BASE
    return str(cfg.get("base_url") or "")


def takes_strict_schema(cfg: dict) -> bool:
    """Does this provider honour OpenAI's strict json_schema response_format? Only OpenAI's own
    API is relied on; everything else gets the schema in the prompt."""
    return cfg.get("provider") == "openai"


# ── the request the runner may send ───────────────────────────────

MAX_MESSAGES = 150
MAX_TEXT = 400_000                  # characters in all
MAX_IMAGES = 8
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_OUT_TOKENS = 8192
MAX_BODY_BYTES = 16 * 1024 * 1024
_DATA_IMAGE = re.compile(r"^data:image/(png|jpeg|webp|gif);base64,([A-Za-z0-9+/=\s]+)$")
_PASS = ("temperature", "top_p", "seed", "frequency_penalty", "reasoning_effort")


class BadRequest(ValueError):
    """The agent's request is not one that is forwarded."""


def clean_request(body) -> dict:
    """The chat request as it will be forwarded (without model). BadRequest says why not."""
    if not isinstance(body, dict):
        raise BadRequest("the request must be a JSON object")
    if body.get("stream"):
        raise BadRequest("streaming is not supported")
    for k in ("tools", "functions", "tool_choice", "n", "logit_bias", "audio", "modalities"):
        if body.get(k) not in (None, 1 if k == "n" else None):
            raise BadRequest(f"'{k}' is not supported")
    msgs = body.get("messages")
    if not isinstance(msgs, list) or not 0 < len(msgs) <= MAX_MESSAGES:
        raise BadRequest(f"messages must be a list of 1-{MAX_MESSAGES}")
    out, text, images = [], 0, 0
    for m in msgs:
        if not isinstance(m, dict) or m.get("role") not in ("system", "user", "assistant", "developer"):
            raise BadRequest("each message needs a role: system, user or assistant")
        c = m.get("content")
        if isinstance(c, str):
            text += len(c)
            parts = c
        elif isinstance(c, list):
            parts = []
            for p in c:
                if not isinstance(p, dict):
                    raise BadRequest("a content part must be an object")
                if p.get("type") == "text" and isinstance(p.get("text"), str):
                    text += len(p["text"])
                    parts.append({"type": "text", "text": p["text"]})
                elif p.get("type") == "image_url" and isinstance(p.get("image_url"), dict):
                    url = str(p["image_url"].get("url") or "")
                    mt = _DATA_IMAGE.match(url)
                    if not mt:
                        raise BadRequest("images must be inline (data:image/...;base64), never a link")
                    if len(mt.group(2)) * 3 // 4 > MAX_IMAGE_BYTES:
                        raise BadRequest(f"an image is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
                    images += 1
                    detail = p["image_url"].get("detail")
                    parts.append({"type": "image_url", "image_url": {"url": url, **({"detail": detail} if detail in ("auto", "low", "high") else {})}})
                else:
                    raise BadRequest("only text and inline image parts are supported")
        elif c is None and m["role"] == "assistant":
            parts = ""
        else:
            raise BadRequest("content must be text or a list of parts")
        out.append({"role": "system" if m["role"] == "developer" else m["role"], "content": parts})
    if text > MAX_TEXT:
        raise BadRequest("the request is too long")
    if images > MAX_IMAGES:
        raise BadRequest(f"at most {MAX_IMAGES} images per request")
    req = {"messages": out}
    for k in _PASS:
        if body.get(k) is not None:
            req[k] = body[k]
    toks = body.get("max_completion_tokens") or body.get("max_tokens")
    req["max_tokens"] = min(int(toks), MAX_OUT_TOKENS) if isinstance(toks, int) and toks > 0 else 4096
    rf = body.get("response_format")
    if rf is not None:
        if not (isinstance(rf, dict) and rf.get("type") in ("text", "json_object", "json_schema")):
            raise BadRequest("response_format must be text, json_object or json_schema")
        if rf["type"] == "json_schema" and not isinstance((rf.get("json_schema") or {}).get("schema"), dict):
            raise BadRequest("json_schema needs a schema")
        req["response_format"] = rf
    return req


def _schema_to_prompt(req: dict) -> dict:
    """For a provider without strict JSON output: the schema goes into the system message."""
    rf = req.get("response_format")
    if not rf or rf.get("type") == "text":
        return {k: v for k, v in req.items() if k != "response_format"}
    note = ("\n\nAnswer with ONE JSON object and nothing else - no markdown, no explanation."
            + (f" It must match this JSON schema:\n{json.dumps(rf['json_schema']['schema'], separators=(',', ':'))}"
               if rf["type"] == "json_schema" else ""))
    msgs = [dict(m) for m in req["messages"]]
    if msgs and msgs[0]["role"] == "system":
        c = msgs[0]["content"]
        msgs[0]["content"] = c + note if isinstance(c, str) else list(c) + [{"type": "text", "text": note}]
    else:
        msgs.insert(0, {"role": "system", "content": note.strip()})
    return {**{k: v for k, v in req.items() if k != "response_format"}, "messages": msgs}


def just_the_json(text: str) -> str:
    """The JSON object in a model's answer: without ```fences or words around it."""
    t = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text or "").strip()
    if t.startswith("{"):
        return t
    a, b = t.find("{"), t.rfind("}")
    return t[a:b + 1] if 0 <= a < b else t


# ── sending it ────────────────────────────────────────────────────

FORWARD_TIMEOUT = 120.0


def _client(cfg: dict):
    from openai import OpenAI
    return OpenAI(api_key=cfg.get("api_key") or "not-needed", base_url=openai_base(cfg), timeout=FORWARD_TIMEOUT, max_retries=1)


class ProviderError(RuntimeError):
    """The provider refused or failed; the message is safe to show (the key is redacted)."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def forward(cfg: dict, req: dict, *, client_factory=None) -> dict:
    """The provider's answer as an OpenAI chat completion dict: {"id", "object", "created",
    "model", "choices": [{"index", "message": {"role", "content"}, "finish_reason"}], "usage"}."""
    from core.llm import friendly_llm_error
    if not cfg.get("model"):
        raise ProviderError("No model is chosen for the browser agent (Settings → AI model)", 400)
    strict = takes_strict_schema(cfg)
    send = req if strict else _schema_to_prompt(req)
    wanted_json = bool(req.get("response_format")) and req["response_format"].get("type") != "text"
    client = (client_factory or _client)(cfg)
    try:
        r = client.chat.completions.create(model=cfg["model"], **send)
    except Exception as e:
        status = getattr(e, "status_code", None)
        raise ProviderError(friendly_llm_error(e, cfg), 429 if status == 429 else 502) from None
    choice = r.choices[0] if getattr(r, "choices", None) else None
    if choice is None:
        raise ProviderError("The provider sent an empty answer")
    content = choice.message.content or ""
    if wanted_json and not strict:
        content = just_the_json(content)
    u = getattr(r, "usage", None)
    usage = {"prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0), "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0)}
    if not usage["prompt_tokens"]:                         # a provider that does not say: estimate
        usage["prompt_tokens"] = estimate_prompt_tokens(req)
        usage["completion_tokens"] = usage["completion_tokens"] or len(content) // 4
    usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
    from core import usage as meter
    meter.record(cfg.get("provider", "?"), cfg.get("model", "?"), usage["prompt_tokens"], usage["completion_tokens"],
                 "Browser agent")
    return {"id": f"apex-{int(time.time() * 1000)}", "object": "chat.completion", "created": int(time.time()),
            "model": cfg["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                         "finish_reason": getattr(choice, "finish_reason", None) or "stop"}],
            "usage": usage}


def estimate_prompt_tokens(req: dict) -> int:
    chars, images = 0, 0
    for m in req.get("messages") or []:
        c = m.get("content")
        if isinstance(c, str):
            chars += len(c)
        else:
            for p in c or []:
                if p.get("type") == "text":
                    chars += len(p["text"])
                else:
                    images += 1
    return chars // 4 + images * 1500


# ── cost ──────────────────────────────────────────────────────────

# US dollars per million tokens (input, output) - estimates, for the cap only; unknown
# models are priced high on purpose so the cap errs on the side of stopping early.
PRICES = [
    [r"gpt-4o-mini", 0.15, 0.6], [r"gpt-4\.1-nano|gpt-5(\.\d+)?-nano", 0.1, 0.4], [r"gpt-4\.1-mini", 0.4, 1.6],
    [r"gpt-5(\.\d+)?-mini", 0.25, 2.0], [r"gpt-4\.1", 2.0, 8.0], [r"gpt-4o", 2.5, 10.0], [r"gpt-5", 1.25, 10.0],
    [r"o4-mini", 1.1, 4.4], [r"haiku", 1.0, 5.0], [r"opus-4-[01]|opus-4$|claude-3-opus", 15.0, 75.0], [r"opus", 5.0, 25.0],
    [r"sonnet|claude", 3.0, 15.0], [r"gemini-[a-z0-9.-]*flash-lite", 0.1, 0.4], [r"gemini-[a-z0-9.-]*flash", 0.5, 3.0],
    [r"gemini", 2.0, 12.0], [r"grok", 3.0, 15.0],
]
UNKNOWN_PRICE = (3.0, 15.0)


def price(cfg: dict) -> tuple[float, float, bool]:
    """(input, output) dollars per million tokens, and whether the model is on the list.
    A model served by Ollama on your own machine costs nothing."""
    if cfg.get("provider") == "ollama":
        return 0.0, 0.0, True
    for pattern, i, o in PRICES:
        if re.search(pattern, str(cfg.get("model") or ""), re.I):
            return i, o, True
    return UNKNOWN_PRICE[0], UNKNOWN_PRICE[1], False


def cost(cfg: dict, usage: dict) -> float:
    i, o, _ = price(cfg)
    return (usage.get("prompt_tokens", 0) * i + usage.get("completion_tokens", 0) * o) / 1_000_000


# ── Test agent ────────────────────────────────────────────────────

TEST_HTML = """<!doctype html><html><body style="font:16px Arial;margin:24px;width:520px">
<h2 style="margin:0 0 16px">Apply for Backend Engineer</h2>
<label style="display:block">Notice period<br><input value="45 days" style="font:16px Arial;padding:6px;width:300px"></label>
<label style="display:block;margin-top:12px">Expected CTC (LPA)<br><input value="" style="font:16px Arial;padding:6px;width:300px"></label>
<button style="margin-top:16px;font:16px Arial;padding:8px 16px">Send application</button></body></html>"""
TEST_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["notice_period", "empty_field", "button"],
               "properties": {"notice_period": {"type": "string"}, "empty_field": {"type": "string"}, "button": {"type": "string"}}}
TEST_PROMPT = ("This is a screenshot of a job application form. What is filled in for the notice period, what is the label "
               "of the field that is still empty, and what does the button say? Answer as JSON.")


def render_test_image() -> bytes:
    """A real browser screenshot of TEST_HTML (Playwright's Chromium on this server)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            page = b.new_page(viewport={"width": 600, "height": 330})
            page.set_content(TEST_HTML)
            return page.screenshot()
        finally:
            b.close()


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def test_agent(cfg: dict, *, render=None, client_factory=None) -> dict:
    """{"ok", "detail", "latency_ms"}: one screenshot, one structured answer, checked."""
    png = (render or render_test_image)()
    req = {"messages": [{"role": "user", "content": [
        {"type": "text", "text": TEST_PROMPT},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()}}]}],
        "max_tokens": 1024, "temperature": 0,
        "response_format": {"type": "json_schema", "json_schema": {"name": "form_check", "strict": True, "schema": TEST_SCHEMA}}}
    t0 = time.monotonic()
    try:
        r = forward(cfg, req, client_factory=client_factory)
    except ProviderError as e:
        return {"ok": False, "detail": str(e), "latency_ms": int((time.monotonic() - t0) * 1000)}
    ms = int((time.monotonic() - t0) * 1000)
    content = r["choices"][0]["message"]["content"]
    try:
        got = json.loads(content)
        assert isinstance(got, dict)
    except Exception:
        return {"ok": False, "latency_ms": ms, "detail": f"It did not answer in the agent's JSON format: {content[:120]!r}"}
    misses = []
    if _norm(got.get("notice_period")) not in ("45 days", "45", "45days"):
        misses.append("the notice period")
    if "expected ctc" not in _norm(got.get("empty_field")):
        misses.append("the empty field")
    if "send application" not in _norm(got.get("button")):
        misses.append("the button")
    if misses:
        return {"ok": False, "latency_ms": ms,
                "detail": f"It answered in the right format but misread {', '.join(misses)} - it may not really see the page"}
    return {"ok": True, "latency_ms": ms, "detail": f"Read the form correctly and answered in the agent's format in {ms / 1000:.1f} s"}
