#!/usr/bin/env python3
"""Database tools"""

import json
import re
import time

from ..db import execute_query
from ..config import LOG_TOOL_CALLS

if LOG_TOOL_CALLS:
    from ..logging import tool_logger


def register_database_tools(mcp):
    """Register database-related tools."""

    @mcp.tool()
    def query_database(query: str, database: str = "world", max_rows: int = 100) -> str:
        """Execute SQL query on AzerothCore database (world/characters/auth). Shows the first max_rows rows."""
        start_time = time.time()
        error = None
        result = None
        try:
            max_rows = max(1, max_rows)
            # One row more than shown tells whether there are more
            results = execute_query(query, database, max_rows=max_rows + 1)
            if len(results) > max_rows:
                result = json.dumps({
                    "warning": f"Only the first {max_rows} rows are shown. Use LIMIT/OFFSET or max_rows for more, COUNT(*) for the total.",
                    "results": results[:max_rows]
                }, default=str)
            else:
                result = json.dumps(results, default=str)
            return result
        except Exception as e:
            error_str = str(e)
            error = error_str
            # Provide helpful hint for unknown column errors
            if "Unknown column" in error_str:
                # The error does not name the table, so a query with several tables gets all of them
                tables = dict.fromkeys(re.findall(r'\b(?:FROM|JOIN)\s+`?(\w+)`?', query, re.IGNORECASE))
                calls = " or ".join(f"get_table_schema('{table}')" for table in tables) or "get_table_schema()"
                table_hint = f" Use {calls} to see valid columns."
                result = json.dumps({
                    "error": error_str,
                    "hint": f"Column name not found.{table_hint}"
                })
            else:
                result = json.dumps({"error": error_str})
            return result
        finally:
            if LOG_TOOL_CALLS:
                tool_logger.log_tool_call(
                    tool_name="query_database",
                    category="database",
                    params={"query": query[:100], "database": database},
                    result=result,
                    duration=time.time() - start_time,
                    error=error,
                )

    @mcp.tool()
    def get_table_schema(table_name: str, database: str = "world") -> str:
        """Get column definitions for a database table."""
        start_time = time.time()
        error = None
        result = None
        try:
            results = execute_query(f"DESCRIBE `{table_name}`", database)
            result = json.dumps(results, default=str)
            return result
        except Exception as e:
            error = str(e)
            result = json.dumps({"error": error})
            return result
        finally:
            if LOG_TOOL_CALLS:
                tool_logger.log_tool_call(
                    tool_name="get_table_schema",
                    category="database",
                    params={"table_name": table_name, "database": database},
                    result=result,
                    duration=time.time() - start_time,
                    error=error,
                )

    @mcp.tool()
    def list_tables(database: str = "world", filter_pattern: str = None) -> str:
        """List all tables in a database, optionally only names that contain filter_pattern (% and _ are wildcards)."""
        start_time = time.time()
        error = None
        result = None
        try:
            if filter_pattern:
                results = execute_query("SHOW TABLES LIKE %s", database, (f"%{filter_pattern}%",))
            else:
                results = execute_query("SHOW TABLES", database)

            # Extract table names from result dicts
            tables = [list(row.values())[0] for row in results]
            result = json.dumps(tables)
            return result
        except Exception as e:
            error = str(e)
            result = json.dumps({"error": error})
            return result
        finally:
            if LOG_TOOL_CALLS:
                tool_logger.log_tool_call(
                    tool_name="list_tables",
                    category="database",
                    params={"database": database, "filter_pattern": filter_pattern},
                    result=result,
                    duration=time.time() - start_time,
                    error=error,
                )
