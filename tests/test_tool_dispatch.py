"""Tests for nl_explorer.tool_dispatch."""

from __future__ import annotations

import json
from unittest.mock import patch


@patch("nl_explorer.context_builder.DatasetDAO")
def test_dispatch_list_datasets(mock_dao, mock_flask_app):
    """dispatch_tool_call for list_datasets should call context_builder."""
    mock_dao.find_all.return_value = []

    from nl_explorer.tool_dispatch import dispatch_tool_call

    with mock_flask_app.app_context():
        result = dispatch_tool_call("list_datasets", {})

    payload = json.loads(result["content"])
    assert isinstance(payload, list)
