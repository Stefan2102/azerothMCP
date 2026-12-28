#!/usr/bin/env python3
#
# This file is part of the AzerothCore Project. See AUTHORS file for Copyright information
#
# This program is free software; you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation; either version 2 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with
# this program. If not, see <http://www.gnu.org/licenses/>.
#
"""
SmartAI tools for AzerothCore MCP Server
"""

import json

from ..db import execute_query
from ..config import AZEROTHCORE_SRC_PATH
from ..sai_comment_generator import SaiCommentGenerator


def _mysql_query_for_sai(query: str, database: str = "world"):
    """Wrapper for execute_query that returns results for SAI generator."""
    return execute_query(query, database)


def add_sai_comments(scripts: list, name: str) -> list:
    """Add Keira3-style comments to SmartAI scripts."""
    if not scripts:
        return scripts

    try:
        generator = SaiCommentGenerator(mysql_query_func=_mysql_query_for_sai)
        for script in scripts:
            script["_comment"] = generator.generate_comment(scripts, script, name)
        return scripts
    except Exception:
        return scripts


def get_entity_name(entryorguid: int, source_type: int) -> str:
    """Get entity name for SAI comment generation."""
    table = "gameobject" if source_type == 1 else "creature"
    if source_type not in (0, 1, 9):
        return f"Entity {entryorguid}"
    try:
        if entryorguid < 0:  # script of a single spawn
            result = execute_query(
                f"SELECT t.name FROM {table} s JOIN {table}_template t ON t.entry = s.id WHERE s.guid = %s",
                "world", (-entryorguid,)
            )
        else:
            # Timed action lists are numbered creature entry * 100 + n
            entry = entryorguid // 100 if source_type == 9 else entryorguid
            result = execute_query(f"SELECT name FROM {table}_template WHERE entry = %s", "world", (entry,))
        if result:
            return result[0]["name"]
    except Exception:
        pass
    return f"Entity {entryorguid}"


def _params(script: dict, prefix: str, count: int) -> list:
    """Parameters up to the last one in use. Zeros before it stay, the position is the meaning."""
    values = [script[f"{prefix}_param{i}"] for i in range(1, count + 1)]
    while values and not values[-1]:
        values.pop()
    return values


def compact_script(script: dict) -> dict:
    """The fields of a smart_scripts row that differ from their usual value."""
    compact = {
        "id": script["id"],
        "event": script["event_type"],
        "action": script["action_type"],
        "target": script["target_type"],
    }
    optional = {
        "link": script["link"],
        "phase_mask": script["event_phase_mask"],
        "chance": script["event_chance"] if script["event_chance"] != 100 else None,
        "flags": script["event_flags"],
        "event_params": _params(script, "event", 6),
        "action_params": _params(script, "action", 6),
        "target_params": _params(script, "target", 4),
        "comment": script["comment"],
    }
    position = [script[f"target_{axis}"] for axis in "xyzo"]
    if any(position):
        optional["target_position"] = position
    # A chance of 0 is unusual and has to be visible
    return compact | {k: v for k, v in optional.items() if v or (k == "chance" and v == 0)}


def _called_action_lists(script: dict) -> list[int]:
    """IDs of the timed action lists that a script row can start."""
    params = [script[f"action_param{i}"] for i in range(1, 7)]
    if script["action_type"] == 80:
        return params[:1]
    if script["action_type"] == 87:  # one of these at random
        return [p for p in params if p]
    if script["action_type"] == 88:  # one of this range at random
        return list(range(params[0], min(params[1], params[0] + 99) + 1))
    return []


def _load_smart_events():
    """Lazy load smart events reference data on-demand."""
    from ..data.smart_events import SMART_EVENTS
    return SMART_EVENTS


def _load_smart_actions():
    """Lazy load smart actions reference data on-demand."""
    from ..data.smart_actions import SMART_ACTIONS
    return SMART_ACTIONS


def _load_smart_targets():
    """Lazy load smart targets reference data on-demand."""
    from ..data.smart_targets import SMART_TARGETS
    return SMART_TARGETS


def register_smartai_tools(mcp):
    """Register SmartAI-related tools with the MCP server."""

    @mcp.tool()
    def get_smart_scripts(entryorguid: int, source_type: int = 0, full: bool = False) -> str:
        """Get SmartAI scripts (compacted by default, use full=True for all fields)."""
        try:
            results = execute_query(
                """SELECT * FROM smart_scripts
                   WHERE entryorguid = %s AND source_type = %s
                   ORDER BY id""",
                "world",
                (entryorguid, source_type)
            )
            if not results:
                return json.dumps({
                    "message": f"No SmartAI scripts found for entryorguid={entryorguid}, source_type={source_type}",
                    "hint": "If this is a creature, check if it uses SmartAI (AIName='SmartAI' in creature_template)"
                })

            name = get_entity_name(entryorguid, source_type)

            if full:
                # Return full data with comments
                results = add_sai_comments(results, name)
                return json.dumps(results, default=str)

            compact_scripts = [compact_script(script) for script in results]

            return json.dumps({
                "entity": {"entryorguid": entryorguid, "source_type": source_type, "name": name},
                "script_count": len(compact_scripts),
                "scripts": compact_scripts,
                "_hint": "Use full=True for all fields per script"
            }, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def explain_smart_script(event_type: int = None, action_type: int = None, target_type: int = None,
                             list_all: str = "") -> str:
        """Get documentation for SmartAI event/action/target types. list_all: 'event', 'action' or 'target' lists all types with their names."""
        types = {"event": _load_smart_events, "action": _load_smart_actions, "target": _load_smart_targets}
        if list_all:
            if list_all not in types:
                return json.dumps({"error": "list_all must be 'event', 'action' or 'target'"})
            return json.dumps([
                {"id": type_id, "name": info["name"], "description": info["desc"]}
                for type_id, info in sorted(types[list_all]().items())
            ])

        result = {}
        for kind, type_id in (("event", event_type), ("action", action_type), ("target", target_type)):
            if type_id is not None:
                info = types[kind]().get(type_id)
                result[kind] = {"id": type_id, **info} if info else {"error": f"Unknown {kind} type {type_id}"}
        return json.dumps(result or {"error": "Give event_type, action_type, target_type or list_all"})

    @mcp.tool()
    def trace_script_chain(entryorguid: int, source_type: int = 0) -> str:
        """Debug SmartAI execution flow with links and action lists."""
        try:
            # Get main scripts
            main_scripts = execute_query(
                """SELECT * FROM smart_scripts
                   WHERE entryorguid = %s AND source_type = %s
                   ORDER BY id""",
                "world",
                (entryorguid, source_type)
            )

            if not main_scripts:
                return json.dumps({
                    "message": f"No scripts found for entryorguid={entryorguid}, source_type={source_type}"
                })

            name = get_entity_name(entryorguid, source_type)
            main_scripts = add_sai_comments(main_scripts, name)

            def describe(script):
                info = {
                    "id": script["id"],
                    "comment": script.get("_comment", ""),
                    "event_type": script["event_type"],
                    "action_type": script["action_type"],
                }
                if script["link"]:
                    info["links_to"] = script["link"]
                if lists := _called_action_lists(script):
                    info["calls_action_lists"] = lists
                return info

            # An action list can start further lists
            action_lists = {}
            open_lists = [i for script in main_scripts for i in _called_action_lists(script)]
            while open_lists:
                list_id = open_lists.pop(0)
                if list_id in action_lists:
                    continue
                scripts = execute_query(
                    "SELECT * FROM smart_scripts WHERE entryorguid = %s AND source_type = 9 ORDER BY id",
                    "world",
                    (list_id,)
                )
                action_lists[list_id] = add_sai_comments(scripts, name)
                open_lists += [i for script in scripts for i in _called_action_lists(script)]

            result = {
                "entity": {
                    "entryorguid": entryorguid,
                    "source_type": source_type,
                    "name": name
                },
                "main_scripts": [describe(script) for script in main_scripts],
                "timed_action_lists": {
                    list_id: [describe(script) for script in scripts] if scripts else "missing in smart_scripts"
                    for list_id, scripts in action_lists.items()
                }
            }

            return json.dumps(result, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def get_smartai_source(event_type: int = None, action_type: int = None, target_type: int = None) -> str:
        """Get C++ implementation from SmartScript.cpp."""
        if not AZEROTHCORE_SRC_PATH.exists():
            return json.dumps({
                "error": "AzerothCore source path not configured or not found",
                "hint": "Set AZEROTHCORE_SRC_PATH in your .env file"
            })

        if not any([event_type is not None, action_type is not None, target_type is not None]):
            return json.dumps({
                "error": "Must specify at least one of: event_type, action_type, or target_type"
            })

        smartscript_cpp = AZEROTHCORE_SRC_PATH / "src" / "server" / "game" / "AI" / "SmartScripts" / "SmartScript.cpp"
        if not smartscript_cpp.exists():
            return json.dumps({
                "error": f"SmartScript.cpp not found at {smartscript_cpp}"
            })

        try:
            import re

            with open(smartscript_cpp, 'r', encoding='utf-8') as f:
                content = f.read()

            results = {}

            def find_case_block(type_id, ref_data, context_before=200, context_after=1500):
                """Find a case block by looking up the enum name from reference data."""
                if type_id not in ref_data:
                    return None

                match = re.search(rf"case {re.escape(ref_data[type_id]['name'])}\b", content)
                if not match:
                    return None

                # Cut at line borders, half a line of code is misleading
                start = content.rfind("\n", 0, max(0, match.start() - context_before)) + 1
                end = content.find("\n", match.end() + context_after)
                return content[start:end if end != -1 else len(content)]

            if event_type is not None:
                SMART_EVENTS = _load_smart_events()
                source = find_case_block(event_type, SMART_EVENTS, 200, 1000)
                results["event_source"] = source or f"Event type {event_type} not found in SmartScript.cpp"

            if action_type is not None:
                SMART_ACTIONS = _load_smart_actions()
                source = find_case_block(action_type, SMART_ACTIONS)
                results["action_source"] = source or f"Action type {action_type} not found in SmartScript.cpp"

            if target_type is not None:
                SMART_TARGETS = _load_smart_targets()
                source = find_case_block(target_type, SMART_TARGETS)
                results["target_source"] = source or f"Target type {target_type} not found in SmartScript.cpp"

            return json.dumps(results)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def generate_sai_comments(scripts: list[dict], entity_name: str) -> str:
        """Keira3-style comments for new smart_scripts rows (one or more, together they form one script). For rows in the database use get_smart_scripts with full=True."""
        try:
            generator = SaiCommentGenerator(mysql_query_func=_mysql_query_for_sai)
            for script in scripts:
                script["_comment"] = generator.generate_comment(scripts, script, entity_name)
            return json.dumps(scripts, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})
