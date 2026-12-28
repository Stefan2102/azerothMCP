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
Conditions tools for AzerothCore MCP Server
"""

import json
from typing import Optional

from ..db import execute_query
from ..spells import load_spells


def _load_source_types():
    """Lazy load condition source types on-demand."""
    from ..data.condition_source_types import SOURCE_TYPES
    return SOURCE_TYPES


def _load_condition_types():
    """Lazy load condition types on-demand."""
    from ..data.condition_types import CONDITION_TYPES
    return CONDITION_TYPES


# Condition types whose first value is an ID in one of these tables
REFERENCED_TABLES = {
    **dict.fromkeys((2, 3), ("item_template", "entry")),
    **dict.fromkeys((8, 9, 14, 28, 43, 47), ("quest_template", "ID")),
    29: ("creature_template", "entry"),
    30: ("gameobject_template", "entry"),
}
SPELL_CONDITIONS = (1, 25)


def _condition_info(condition_type: int) -> dict:
    """Name and documentation of a condition type. Negative types point to a reference template."""
    if condition_type < 0:
        return {
            "name": f"REFERENCE {condition_type}",
            "description": f"Uses the conditions with SourceTypeOrReferenceId = {condition_type}",
        }
    return _load_condition_types().get(condition_type, {"name": "UNKNOWN", "description": "Unknown condition type"})


def _broken_reference(condition: dict) -> str | None:
    """What a condition points to that does not exist."""
    condition_type, value = condition["ConditionTypeOrReference"], condition["ConditionValue1"]
    if condition_type < 0:
        if not execute_query("SELECT 1 FROM conditions WHERE SourceTypeOrReferenceId = %s LIMIT 1", "world", (condition_type,)):
            return f"reference template {condition_type}"
    elif condition_type in REFERENCED_TABLES:
        table, key = REFERENCED_TABLES[condition_type]
        if not execute_query(f"SELECT 1 FROM {table} WHERE {key} = %s", "world", (value,)):
            return f"{value} in {table}"
    elif condition_type in SPELL_CONDITIONS:
        if value not in load_spells().by_id:
            return f"spell {value}"
    return None


def register_condition_tools(mcp):
    """Register condition-related tools with the MCP server."""

    @mcp.tool()
    def get_conditions(
        source_type: int,
        source_entry: int,
        source_group: Optional[int] = None,
        source_id: Optional[int] = None
    ) -> str:
        """Get conditions for a specific source (loot, gossip, quest, SmartAI, vendor, etc.)."""
        try:
            SOURCE_TYPES = _load_source_types()

            # Build query
            query = "SELECT * FROM conditions WHERE SourceTypeOrReferenceId = %s AND SourceEntry = %s"
            params = [source_type, source_entry]

            if source_group is not None:
                query += " AND SourceGroup = %s"
                params.append(source_group)

            if source_id is not None:
                query += " AND SourceId = %s"
                params.append(source_id)

            query += " ORDER BY ElseGroup, ConditionTypeOrReference"

            results = execute_query(query, "world", tuple(params))

            if not results:
                return json.dumps({
                    "message": f"No conditions found for source_type={source_type}, source_entry={source_entry}",
                    "source_type_info": SOURCE_TYPES.get(source_type, {"name": "UNKNOWN"})
                })

            # Enhance results with explanations
            enhanced = []
            for row in results:
                cond_type = row.get("ConditionTypeOrReference", 0)
                cond_info = _condition_info(cond_type)

                enhanced_row = dict(row)
                enhanced_row["_condition_type_name"] = cond_info.get("name", "UNKNOWN")
                enhanced_row["_condition_description"] = cond_info.get("description", "")
                enhanced_row["_value1_meaning"] = cond_info.get("value1", "")
                enhanced_row["_value2_meaning"] = cond_info.get("value2", "")
                enhanced_row["_value3_meaning"] = cond_info.get("value3", "")

                # Add inverted explanation if applicable
                if row.get("NegativeCondition"):
                    enhanced_row["_inverted"] = "YES - condition is INVERTED (must NOT match)"

                enhanced.append(enhanced_row)

            source_info = SOURCE_TYPES.get(source_type, {"name": "UNKNOWN"})

            return json.dumps({
                "source_type_info": source_info,
                "conditions": enhanced,
                "logic_explanation": (
                    "Conditions with the SAME ElseGroup are ANDed together. "
                    "Different ElseGroups are ORed. "
                    "The overall condition passes if ANY ElseGroup passes."
                )
            }, default=str)

        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def explain_condition(
        source_type: Optional[int] = None,
        condition_type: Optional[int] = None,
        list_all: str = ""
    ) -> str:
        """Get documentation for condition source types and condition types. list_all: 'source' or 'condition' lists all types."""
        SOURCE_TYPES = _load_source_types()
        CONDITION_TYPES = _load_condition_types()

        if list_all:
            types = {"source": SOURCE_TYPES, "condition": CONDITION_TYPES}.get(list_all)
            if types is None:
                return json.dumps({"error": "list_all must be 'source' or 'condition'"})
            return json.dumps([
                {"id": type_id, "name": info["name"], "description": info["description"]}
                for type_id, info in sorted(types.items())
            ])

        result = {}

        if source_type is not None:
            if source_type in SOURCE_TYPES:
                result["source_type"] = SOURCE_TYPES[source_type]
            else:
                result["source_type"] = {
                    "error": f"Unknown source type {source_type}",
                    "valid_range": "0-30"
                }

        if condition_type is not None:
            if condition_type in CONDITION_TYPES:
                result["condition_type"] = CONDITION_TYPES[condition_type]
            else:
                result["condition_type"] = {
                    "error": f"Unknown condition type {condition_type}",
                    "valid_range": "0-49, 101-106"
                }

        if source_type is None and condition_type is None:
            # Return summary of all types
            result["source_types_summary"] = {
                k: {"name": v["name"], "description": v["description"]}
                for k, v in SOURCE_TYPES.items()
            }
            result["common_condition_types"] = {
                k: {"name": v["name"], "description": v["description"]}
                for k, v in CONDITION_TYPES.items()
                if k in [1, 2, 5, 6, 8, 9, 12, 15, 16, 27, 29, 30, 36, 47]
            }
            result["usage_tip"] = (
                "Call with source_type=X or condition_type=X for detailed info. "
                "Example: explain_condition(source_type=15) for gossip menu option details."
            )

        return json.dumps(result)

    @mcp.tool()
    def diagnose_conditions(
        source_type: int,
        source_entry: int,
        source_group: Optional[int] = None
    ) -> str:
        """Check conditions for broken references and common issues."""
        try:
            # First get the conditions
            query = "SELECT * FROM conditions WHERE SourceTypeOrReferenceId = %s AND SourceEntry = %s"
            params = [source_type, source_entry]

            if source_group is not None:
                query += " AND SourceGroup = %s"
                params.append(source_group)

            query += " ORDER BY ElseGroup, ConditionTypeOrReference"

            conditions = execute_query(query, "world", tuple(params))

            if not conditions:
                return json.dumps({
                    "message": f"No conditions found for source_type={source_type}, source_entry={source_entry}"
                })

            issues = []

            for cond in conditions:
                try:
                    missing = _broken_reference(cond)
                except OSError as e:
                    issues.append({"severity": "INFO", "issue": f"Spell not checked, Spell.dbc is not readable: {e}"})
                    continue
                if missing:
                    issues.append({
                        "severity": "ERROR",
                        "condition_id": f"ElseGroup={cond['ElseGroup']}",
                        "issue": f"{_condition_info(cond['ConditionTypeOrReference'])['name']} points to missing {missing}",
                        "fix_hint": "Add the missing row or correct the condition"
                    })

            # Compact conditions 
            conditions_compact = []
            for cond in conditions:
                cond_type = cond.get("ConditionTypeOrReference", 0)
                cond_info = _condition_info(cond_type)

                compact = {
                    "ElseGroup": cond.get("ElseGroup"),
                    "ConditionType": cond_type,
                    "ConditionName": cond_info.get("name", "UNKNOWN"),
                    "Value1": cond.get("ConditionValue1"),
                    "Value2": cond.get("ConditionValue2"),
                }

                if cond.get("ConditionValue3"):
                    compact["Value3"] = cond["ConditionValue3"]
                if cond.get("NegativeCondition"):
                    compact["Inverted"] = True
                if cond.get("Comment"):
                    compact["Comment"] = cond["Comment"]

                conditions_compact.append(compact)

            return json.dumps({
                "source_type": source_type,
                "source_entry": source_entry,
                "source_group": source_group,
                "total_conditions": len(conditions),
                "total_issues": len(issues),
                "issues": issues,
                "conditions": conditions_compact,
                "_hint": "Use get_conditions() for full condition details with explanations"
            }, default=str)

        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_conditions(
        condition_type: Optional[int] = None,
        condition_value1: Optional[int] = None,
        source_type: Optional[int] = None,
        limit: int = 50
    ) -> str:
        """Search for conditions by type or value."""
        try:
            SOURCE_TYPES = _load_source_types()

            query_parts = ["SELECT * FROM conditions WHERE 1=1"]
            params = []

            if condition_type is not None:
                query_parts.append("AND ConditionTypeOrReference = %s")
                params.append(condition_type)

            if condition_value1 is not None:
                query_parts.append("AND ConditionValue1 = %s")
                params.append(condition_value1)

            if source_type is not None:
                query_parts.append("AND SourceTypeOrReferenceId = %s")
                params.append(source_type)

            query_parts.append(f"LIMIT {min(limit, 100)}")

            results = execute_query(" ".join(query_parts), "world", tuple(params))

            if not results:
                return json.dumps({"message": "No conditions found matching criteria"})

            # Enhance with type names
            enhanced = []
            for row in results:
                enhanced_row = dict(row)
                st = row.get("SourceTypeOrReferenceId", 0)
                ct = row.get("ConditionTypeOrReference", 0)
                enhanced_row["_source_type_name"] = SOURCE_TYPES.get(st, {}).get("name", "UNKNOWN")
                enhanced_row["_condition_type_name"] = _condition_info(ct)["name"]
                enhanced.append(enhanced_row)

            return json.dumps({
                "count": len(enhanced),
                "conditions": enhanced
            }, default=str)

        except Exception as e:
            return json.dumps({"error": str(e)})
