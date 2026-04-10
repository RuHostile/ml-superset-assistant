# superset_config_custom.py
#
# Drop this file into your custom Superset image at:
#   /app/pythonpath/superset_config_docker.py
#
# It enables the NL Explorer extension. Defaults target Ollama (no API key).
# Override with environment variables at runtime.
#
# Local Superset CLI: set those in the shell, not in this file, e.g. PowerShell:
#   $env:FLASK_APP = "superset"
#   $env:SUPERSET_SECRET_KEY = "<generated-secret>"   # optional; SECRET_KEY below also works

import os
import secrets

# Superset refuses the stock placeholder secret; set SUPERSET_SECRET_KEY for stable sessions.
SECRET_KEY = "vcQ0eWvNIh9ObXc1n4aLR8T8W6yonl9nViwlfoaBwZ8=" # os.environ.get("SUPERSET_SECRET_KEY") or secrets.token_hex(32)

# Enable the Superset extension system (used by newer extension loaders; harmless on 5.x)
FEATURE_FLAGS = {
    "ENABLE_EXTENSIONS": True,
}

import nl_explorer

LOCAL_EXTENSIONS = [nl_explorer.extension_path()]

# Required on Apache Superset 5.x: the manifest/LOCAL_EXTENSIONS path does not call our
# entrypoint — register() injects tail_js_custom_extra.html (floating Ask Data button) and
# mounts /nl-explorer/ + the REST API.
def FLASK_APP_MUTATOR(app):  # noqa: N802  # Flask / Superset config naming convention
    from nl_explorer.entrypoint import register

    register(app)

# --- NL Explorer (Ollama HTTP via ollama_llm_service) ---
# Use a model that supports tool/function calling — not plain "llama3" (Ollama rejects tools).
# Example: ollama pull llama3.2
# See https://ollama.com/search?c=tool
#
# Environment variables:
#   NL_EXPLORER_MODEL     Model (default ollama/llama3.2; "ollama/" prefix is stripped for Ollama)
#   NL_EXPLORER_API_BASE  Ollama HTTP API (default: http://127.0.0.1:11434)

NL_EXPLORER_CONFIG = {
    "model": os.environ.get("NL_EXPLORER_MODEL", "ollama/llama3.2"),
    "streaming": True,
    "max_datasets_in_context": 20,
}

if "NL_EXPLORER_API_BASE" in os.environ:
    base = os.environ["NL_EXPLORER_API_BASE"].strip()
    if base:
        NL_EXPLORER_CONFIG["api_base"] = base
else:
    NL_EXPLORER_CONFIG["api_base"] = "http://127.0.0.1:11434"
