#!/usr/bin/env python3
"""Creature/NPC tools"""

import json
import time

from ..db import execute_query
from ..config import LOG_TOOL_CALLS
from .smartai import compact_script

if LOG_TOOL_CALLS:
    from ..logging import tool_logger


def _smart_scripts(creature: dict) -> dict:
    """The SmartAI scripts of a creature, or why it has none."""
    if creature["AIName"] != "SmartAI":
        return {"uses_smartai": False, "note": f"Creature uses {creature['AIName'] or 'default AI'}, not SmartAI"}
    rows = execute_query("SELECT * FROM smart_scripts WHERE entryorguid = %s AND source_type = 0 ORDER BY id",
                         "world", (creature["entry"],))
    result = {"uses_smartai": True, "script_count": len(rows), "scripts": [compact_script(row) for row in rows]}
    if not rows:
        result["note"] = "No scripts found (creature has SmartAI but no scripts)"
    return result


def register_creature_tools(mcp):
    """Register creature-related tools."""

    @mcp.tool()
    def get_creature_template(entry: int, full: bool = False, scripts: bool = False) -> str:
        """Get creature_template data (compacted by default, use full=True for all fields). scripts=True adds its SmartAI scripts."""
        start_time = time.time()
        error = None
        result = None
        try:
            results = execute_query(
                "SELECT * FROM creature_template WHERE entry = %s",
                "world",
                (entry,)
            )
            if not results:
                result = json.dumps({"error": f"No creature found with entry {entry}"})
                return result

            creature = results[0]

            script_info = _smart_scripts(creature) if scripts else {}
            if full:
                result = json.dumps(creature | script_info, default=str)
                return result

            # Return essential fields only
            compact = {
                "entry": creature["entry"],
                "name": creature["name"],
                "subname": creature.get("subname"),
                "level": f"{creature['minlevel']}-{creature['maxlevel']}",
                "faction": creature["faction"],
                "type": creature["type"],
                "rank": creature["rank"],
                "AIName": creature.get("AIName"),
                "ScriptName": creature.get("ScriptName"),
            }

            # Add optional fields only if non-zero/non-empty
            if creature.get("npcflag"):
                compact["npcflag"] = creature["npcflag"]
            if creature.get("gossip_menu_id"):
                compact["gossip_menu_id"] = creature["gossip_menu_id"]
            if creature.get("lootid"):
                compact["lootid"] = creature["lootid"]
            compact["_hint"] = "Use full=True for all fields"
            result = json.dumps(compact | script_info, default=str)
            return result
        except Exception as e:
            error = str(e)
            result = json.dumps({"error": error})
            return result
        finally:
            if LOG_TOOL_CALLS:
                tool_logger.log_tool_call(
                    tool_name="get_creature_template",
                    category="creatures",
                    params={"entry": entry, "full": full, "scripts": scripts},
                    result=result,
                    duration=time.time() - start_time,
                    error=error,
                )

    @mcp.tool()
    def search_creatures(name_pattern: str, limit: int = 20) -> str:
        """Search for creatures by name pattern."""
        start_time = time.time()
        error = None
        result = None
        try:
            results = execute_query(
                f"SELECT entry, name, subname, minlevel, maxlevel FROM creature_template WHERE name LIKE %s LIMIT {min(limit, 100)}",
                "world",
                (f"%{name_pattern}%",)
            )
            result = json.dumps(results, default=str)
            return result
        except Exception as e:
            error = str(e)
            result = json.dumps({"error": error})
            return result
        finally:
            if LOG_TOOL_CALLS:
                tool_logger.log_tool_call(
                    tool_name="search_creatures",
                    category="creatures",
                    params={"name_pattern": name_pattern, "limit": limit},
                    result=result,
                    duration=time.time() - start_time,
                    error=error,
                )
