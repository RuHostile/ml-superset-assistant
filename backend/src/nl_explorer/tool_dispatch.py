"""
Execute NL Explorer tool calls (datasets, SQL, charts) inside Superset.

Shared by ``ollama_llm_service`` and the REST ``/execute`` endpoint.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def dispatch_tool_call(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """
    Dispatch a tool call from the LLM to the appropriate executor.

    Returns a dict suitable for appending to the conversation as a tool message.
    """
    from nl_explorer import chart_creator, context_builder

    try:
        if tool_name == "list_datasets":
            ctx = context_builder.get_user_context()
            result = ctx["datasets"]
        elif tool_name == "get_dataset_schema":
            ctx = context_builder.get_user_context(dataset_id=arguments["dataset_id"], max_columns=200)
            result = ctx["datasets"][0] if ctx["datasets"] else {}
        elif tool_name == "run_sql":
            result = _run_sql(arguments)
        elif tool_name == "preview_chart":
            result = chart_creator.preview_chart(
                dataset_id=arguments["dataset_id"],
                viz_type=arguments["viz_type"],
                form_data=arguments.get("form_data", {}),
            )
        elif tool_name == "create_chart":
            result = chart_creator.create_chart(
                slice_name=arguments["slice_name"],
                datasource_id=arguments["datasource_id"],
                viz_type=arguments["viz_type"],
                params=arguments.get("params", {}),
            )
        elif tool_name == "create_dashboard":
            result = chart_creator.create_dashboard(
                title=arguments["title"],
                chart_ids=arguments["chart_ids"],
            )
        else:
            result = {"error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        logger.exception("Tool call %s failed", tool_name)
        result = {"error": str(exc)}

    return {
        "role": "tool",
        "name": tool_name,
        "content": json.dumps(result),
    }


def _run_sql(arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute SQL directly via the database engine."""
    from superset.daos.database import DatabaseDAO

    database_id = arguments["database_id"]
    sql = arguments["sql"]
    limit = int(arguments.get("limit", 100))

    database = DatabaseDAO.find_by_id(database_id)
    if not database:
        return {"error": f"Database {database_id} not found"}

    if "limit" not in sql.lower():
        sql = f"{sql.rstrip(';')} LIMIT {limit}"

    try:
        df = database.get_df(sql)
        return {
            "columns": list(df.columns),
            "rows": df.head(limit).values.tolist(),
            "row_count": len(df),
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("SQL execution failed: %s", exc)
        return {"error": str(exc)}


__all__ = ["dispatch_tool_call"]
