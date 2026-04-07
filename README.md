# superset-nl-explorer

A natural language LLM interface for [Apache Superset](https://superset.apache.org/), packaged as a deployable extension plugin.

Users can type natural language queries in an embedded chat panel to explore data, preview charts, and create dashboards — without writing SQL or touching the chart builder.

---

## Features

- 💬 **Embedded chat UI** — dedicated "Ask Data" page + floating panel in Explore and Dashboard views
- 🤖 **Ollama integration** — chat runs against a local or remote [Ollama](https://ollama.com/) server (`POST /api/chat` via `ollama_llm_service.py`)
- 📊 **Chart & dashboard creation** — LLM can preview charts (Explore links), save charts, and build dashboards
- 🔒 **Superset-native security** — all endpoints require Superset authentication; SQL execution and chart creation respect existing dataset/database permissions
- 📦 **Plugin architecture** — no core Superset modifications required; deployed as a `.supx` extension or pip package

---

## Quickstart

### 1. Build and install

```bash
# Install uv (if not already)
curl -Lsf https://astral.sh/uv/install.sh | sh

# Clone and set up the dev environment
git clone <repo-url> superset_llm_explorer
cd superset_llm_explorer
uv sync --group dev

# Build the Python wheel
uv build
```

### 2. Add to your custom Superset image

```dockerfile
FROM apache/superset:5.0.0
COPY dist/*.whl /tmp/
RUN pip install /tmp/*.whl
COPY superset_config_custom.py /app/pythonpath/superset_config_docker.py
```

### 3. Configure the LLM

Edit `superset_config_custom.py` (or set environment variables):

```python
NL_EXPLORER_CONFIG = {
    # Must support tool calling — not plain llama3. See https://ollama.com/search?c=tool
    "model": "ollama/llama3.2",
    "api_base": "http://127.0.0.1:11434",
    "streaming": True,
}
```

### 4. Enable the extension

```python
FEATURE_FLAGS = {"ENABLE_EXTENSIONS": True}

import nl_explorer
LOCAL_EXTENSIONS = [nl_explorer.extension_path()]
```

---

## Configuration Reference

All settings go in `superset_config.py` under the `NL_EXPLORER_CONFIG` dict.

| Key | Default | Description |
|-----|---------|-------------|
| `model` | `"ollama/llama3.2"` | Ollama model with **tool support** (`ollama/` prefix optional; plain `llama3` does not support tools) |
| `api_base` | `http://127.0.0.1:11434` | Ollama HTTP API base URL |
| `streaming` | `True` | Enable SSE streaming responses |
| `max_tokens` | (unset) | Passed to Ollama as `num_predict` when set |
| `max_datasets_in_context` | `20` | Max datasets included in system prompt |

---

## API Endpoints

All endpoints live under `/api/v1/nl_explorer/` and require Superset authentication.

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/context` | List datasets available to the current user |
| `POST` | `/chat` | Send a message, receive LLM response + actions |
| `POST` | `/chat` (stream=true) | SSE streaming chat |
| `POST` | `/execute` | Execute a structured action (create chart, etc.) |
| `GET` | `/config` | Non-sensitive plugin configuration |

---

## Development

```bash
# Run tests
uv run pytest

# Run with coverage
uv run pytest --cov=nl_explorer tests/

# Build frontend
cd frontend && npm install && npm run build

# Build the wheel
uv build
```

---

## Architecture

```
Chat UI (React)
    │
    ▼
POST /api/v1/nl_explorer/chat
    │
    ▼
NLExplorerRestApi.chat()
    ├── context_builder.get_user_context()  ← Superset DatasetDAO
    ├── prompts/system.py                   ← Build system prompt
    └── ollama_llm_service.chat()           ← Ollama HTTP /api/chat
            │
            ▼ (tool calls)
    tool_dispatch.dispatch_tool_call()
            ├── context_builder             ← list/describe datasets
            ├── chart_creator.preview_chart ← Explore URL
            ├── chart_creator.create_chart  ← Superset CreateChartCommand
            └── chart_creator.create_dashboard
```

---

## License

MIT
