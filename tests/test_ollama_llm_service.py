"""Tests for nl_explorer.ollama_llm_service."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch


@patch("nl_explorer.ollama_llm_service.httpx.Client")
def test_ollama_chat_text(mock_client_cls, mock_flask_app):
    from nl_explorer.ollama_llm_service import chat

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "message": {"role": "assistant", "content": "Hello from Ollama"},
    }
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = None
    mock_client.post.return_value = mock_resp
    mock_client_cls.return_value = mock_client

    mock_flask_app.config["NL_EXPLORER_CONFIG"] = {
        "model": "llama3.2",
        "api_base": "http://127.0.0.1:11434",
    }

    with mock_flask_app.app_context():
        result = chat([{"role": "user", "content": "hi"}], stream=False)

    assert result["message"] == "Hello from Ollama"
    assert result["tool_calls"] == []
    mock_client.post.assert_called_once()
    url, kwargs = mock_client.post.call_args
    assert "/api/chat" in url[0]
    assert kwargs["json"]["model"] == "llama3.2"


@patch("nl_explorer.ollama_llm_service.httpx.Client")
def test_ollama_chat_tool_calls(mock_client_cls, mock_flask_app):
    from nl_explorer.ollama_llm_service import chat

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "tc1",
                    "function": {"name": "list_datasets", "arguments": "{}"},
                }
            ],
        },
    }
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = None
    mock_client.post.return_value = mock_resp
    mock_client_cls.return_value = mock_client

    mock_flask_app.config["NL_EXPLORER_CONFIG"] = {"model": "ollama/llama3.2"}

    with mock_flask_app.app_context():
        result = chat([{"role": "user", "content": "list datasets"}], stream=False)

    assert result["tool_calls"][0]["name"] == "list_datasets"
    assert result["tool_calls"][0]["arguments"] == {}
    call_json = mock_client.post.call_args[1]["json"]
    assert call_json["model"] == "llama3.2"


@patch("nl_explorer.ollama_llm_service.httpx.Client")
def test_ollama_payload_matches_ollama_api(mock_client_cls, mock_flask_app):
    """Tools use ``number`` not ``integer``; tool history uses ``tool_name`` (Ollama docs)."""
    from nl_explorer.ollama_llm_service import chat
    from nl_explorer.prompts.tools import TOOLS

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"message": {"role": "assistant", "content": "ok"}}
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = None
    mock_client.post.return_value = mock_resp
    mock_client_cls.return_value = mock_client

    mock_flask_app.config["NL_EXPLORER_CONFIG"] = {"model": "llama3.2"}

    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "x1",
                    "type": "function",
                    "function": {"name": "list_datasets", "arguments": "{}"},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "x1", "tool_name": "list_datasets", "content": "{}"},
    ]

    with mock_flask_app.app_context():
        chat(messages=messages, tools=TOOLS, stream=False)

    payload = mock_client.post.call_args[1]["json"]
    get_schema = next(
        t["function"]["parameters"]
        for t in payload["tools"]
        if t["function"]["name"] == "get_dataset_schema"
    )
    assert get_schema["properties"]["dataset_id"]["type"] == "number"

    tool_msg = payload["messages"][-1]
    assert tool_msg["role"] == "tool"
    assert tool_msg["tool_name"] == "list_datasets"
    assert "tool_call_id" not in tool_msg

    asst = payload["messages"][-2]
    assert asst["tool_calls"][0]["function"]["arguments"] == {}
