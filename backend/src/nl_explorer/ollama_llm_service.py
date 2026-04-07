"""
Ollama LLM service for NL Explorer (HTTP ``POST /api/chat``).

Tool execution uses :mod:`nl_explorer.tool_dispatch`.
"""

from __future__ import annotations

import copy
import json
import logging
from collections.abc import Generator
from typing import Any

try:
    import httpx
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "ollama_llm_service requires httpx. Install with: pip install httpx"
    ) from exc

from nl_explorer.tool_dispatch import dispatch_tool_call

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_BASE = "http://127.0.0.1:11434"
# Must be a model with tool-calling support (plain "llama3" does not support tools in Ollama).
DEFAULT_MODEL = "llama3.2"
REQUEST_TIMEOUT = httpx.Timeout(120.0, connect=30.0)


def _get_config() -> dict[str, Any]:
    from flask import current_app

    return current_app.config.get("NL_EXPLORER_CONFIG", {})


def _ollama_base() -> str:
    cfg = _get_config()
    base = cfg.get("api_base") or DEFAULT_OLLAMA_BASE
    return str(base).rstrip("/")


def _ollama_model() -> str:
    """Strip ``ollama/`` prefix when present (convenience for config strings)."""
    cfg = _get_config()
    m = str(cfg.get("model", DEFAULT_MODEL))
    if m.startswith("ollama/"):
        return m.split("/", 1)[1]
    return m


def _normalize_tool_calls(raw: Any) -> list[dict[str, Any]]:
    """Map Ollama/OpenAI-style tool_calls to NL Explorer's dict format."""
    out: list[dict[str, Any]] = []
    if not raw:
        return out
    for i, tc in enumerate(raw):
        if not isinstance(tc, dict):
            continue
        fn = tc.get("function") or {}
        name = fn.get("name") or tc.get("name") or ""
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except json.JSONDecodeError:
                args = {"_raw": args}
        elif args is None:
            args = {}
        tid = tc.get("id") or f"ollama_tool_{i}"
        out.append({"id": tid, "name": name, "arguments": args})
    return out


def _as_text(content: Any) -> str:
    if content is None:
        return ""
    return content if isinstance(content, str) else str(content)


def _sanitize_tool_parameters_schema(obj: Any) -> Any:
    """
    Ollama's tool parser is picky: omit empty ``required``, drop ``default``, and use
    ``number`` instead of JSON Schema ``integer`` where needed.
    """
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for key, val in obj.items():
            if key == "required" and isinstance(val, list) and len(val) == 0:
                continue
            if key == "default":
                continue
            if key == "type" and val == "integer":
                out[key] = "number"
            else:
                out[key] = _sanitize_tool_parameters_schema(val)
        return out
    if isinstance(obj, list):
        return [_sanitize_tool_parameters_schema(x) for x in obj]
    return obj


def _tools_for_ollama(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = copy.deepcopy(tools)
    for entry in out:
        fn = entry.get("function")
        if isinstance(fn, dict) and "parameters" in fn:
            fn["parameters"] = _sanitize_tool_parameters_schema(fn["parameters"])
    return out


def _messages_for_ollama(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Map OpenAI-style messages to Ollama's ``/api/chat`` format.

    See Ollama docs: tool results use ``tool_name`` (not ``tool_call_id``); assistant
    ``tool_calls`` use structured ``arguments`` objects, not JSON strings.
    """
    out: list[dict[str, Any]] = []
    for m in messages:
        role = m.get("role")
        if role == "tool":
            name = m.get("tool_name") or m.get("name")
            if not name:
                logger.warning("tool message missing tool_name; Ollama may reject the request")
            out.append(
                {
                    "role": "tool",
                    "content": _as_text(m.get("content")),
                    "tool_name": name or "",
                }
            )
            continue

        if role == "assistant" and m.get("tool_calls"):
            tcs: list[dict[str, Any]] = []
            for tc in m["tool_calls"]:
                fn = tc.get("function") or {}
                raw_name = fn.get("name", "")
                args = fn.get("arguments")
                if isinstance(args, str):
                    try:
                        parsed: Any = json.loads(args) if args.strip() else {}
                    except json.JSONDecodeError:
                        parsed = {}
                elif isinstance(args, dict):
                    parsed = args
                else:
                    parsed = {}
                tcs.append({"function": {"name": raw_name, "arguments": parsed}})
            out.append(
                {
                    "role": "assistant",
                    "content": _as_text(m.get("content")),
                    "tool_calls": tcs,
                }
            )
            continue

        out.append({"role": role, "content": _as_text(m.get("content"))})
    return out


def _ollama_http_error(r: Any) -> ValueError:
    """Build a clear error from a failed Ollama response."""
    body = r.text
    try:
        err = r.json().get("error", body)
    except Exception:
        err = body
    return ValueError(f"Ollama returned {r.status_code}: {err}")


def chat(
    messages: list[dict[str, Any]],
    tools: list[dict] | None = None,
    stream: bool = False,
) -> dict[str, Any] | Generator[str, None, None]:
    """
    Send a chat request to Ollama via ``POST /api/chat``.

    Returns:
    - Non-stream: ``{"message": str, "tool_calls": [...]}``
    - Stream: generator of SSE ``data: {...}\\n\\n`` lines.
    """
    base = _ollama_base()
    model = _ollama_model()
    cfg = _get_config()
    opts: dict[str, Any] = {}
    if cfg.get("max_tokens") is not None:
        opts["num_predict"] = int(cfg["max_tokens"])

    payload: dict[str, Any] = {
        "model": model,
        "messages": _messages_for_ollama(messages),
        "stream": stream,
    }
    if opts:
        payload["options"] = opts
    if tools:
        payload["tools"] = _tools_for_ollama(tools)

    if stream:
        return _stream_chat(base, payload)

    url = f"{base}/api/chat"
    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        r = client.post(url, json=payload)
        if r.status_code >= 400:
            logger.error("Ollama /api/chat error %s: %s", r.status_code, r.text)
            raise _ollama_http_error(r) from None
        data = r.json()

    msg = data.get("message") or {}
    content = msg.get("content") or ""
    tool_calls = _normalize_tool_calls(msg.get("tool_calls"))

    return {
        "message": content,
        "tool_calls": tool_calls,
    }


def _stream_chat(base: str, payload: dict[str, Any]) -> Generator[str, None, None]:
    """Map Ollama NDJSON stream to NL Explorer SSE chunks."""
    url = f"{base}/api/chat"
    payload = {**payload, "stream": True}

    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        with client.stream("POST", url, json=payload) as response:
            if response.status_code >= 400:
                body = response.read().decode("utf-8", errors="replace")
                logger.error("Ollama stream error %s: %s", response.status_code, body)
                err = body
                try:
                    err = json.loads(body).get("error", body)
                except json.JSONDecodeError:
                    pass
                raise ValueError(f"Ollama returned {response.status_code}: {err}") from None

            for line in response.iter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = data.get("message") or {}
                chunk = msg.get("content") or ""
                if chunk:
                    out = json.dumps({"type": "text", "content": chunk})
                    yield f"data: {out}\n\n"
                if data.get("done"):
                    break

    yield "data: [DONE]\n\n"


__all__ = ["chat", "dispatch_tool_call"]
