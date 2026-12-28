"""Tools for the proc system (spell_proc table). The procs of a single spell are part of get_spell."""

import json
from typing import Optional

from ..data.proc_types import (
    PROC_ATTRIBUTES, PROC_FLAGS, PROC_HIT_FLAGS, PROC_SPELL_PHASES, PROC_SPELL_TYPES, SPELL_FAMILY_NAMES,
    SPELL_PROC_SCHEMA, decode_proc_attributes, decode_proc_flags, decode_proc_hit, decode_proc_spell_phase,
    decode_proc_spell_type, get_spell_family_name, parse_mask,
)
from ..db import execute_query


def _list_values(types: dict) -> list[dict]:
    return [{"value": hex(value), **info} for value, info in sorted(types.items())]


def _reference() -> dict:
    """All bitmask values and the fields of spell_proc."""
    return {
        "usage": "Pass a bitmask value to decode only that one, e.g. proc_flags='0x14' or hit_mask=3",
        "ProcFlags": _list_values(PROC_FLAGS),
        "common_proc_flags": {"0x00000014": "Any melee attack done"},
        "SpellTypeMask": _list_values(PROC_SPELL_TYPES),
        "SpellPhaseMask": _list_values(PROC_SPELL_PHASES),
        "HitMask": _list_values(PROC_HIT_FLAGS),
        "common_hit_masks": {"0x00000003": "Normal OR Critical"},
        "AttributesMask": _list_values(PROC_ATTRIBUTES),
        "SpellFamilyNames": [{"id": family, **info} for family, info in sorted(SPELL_FAMILY_NAMES.items())],
        "spell_proc_table": {
            "description": "QAston proc system configuration table (ported from TrinityCore)",
            "fields": SPELL_PROC_SCHEMA,
            "related_tables": {"spell_enchant_proc_data": "Enchantment proc configuration"},
            "usage_example": {
                "description": "Example: Configure Killing Machine to proc on melee crits",
                "SpellId": 51124, "SchoolMask": 0, "SpellFamilyName": 15,
                "SpellFamilyMask0": 0, "SpellFamilyMask1": 0, "SpellFamilyMask2": 0,
                "ProcFlags": "0x00000004", "SpellTypeMask": 1, "SpellPhaseMask": 2, "HitMask": 2,
                "AttributesMask": 0, "ProcsPerMinute": 0, "Chance": 0, "Cooldown": 0, "Charges": 0,
            },
        },
    }


def register_proc_tools(mcp):
    """Register proc-related tools with the MCP server."""

    @mcp.tool()
    def search_spell_procs(
        spell_family: Optional[int] = None,
        proc_flags: Optional[int | str] = None,
        has_ppm: bool = False,
        limit: int = 50
    ) -> str:
        """Search spell_proc entries by spell family, proc flags (any of these bits) and PPM."""
        try:
            query = "SELECT * FROM spell_proc WHERE 1=1"
            params = []
            if spell_family is not None:
                query += " AND SpellFamilyName = %s"
                params.append(spell_family)
            if proc_flags is not None:
                query += " AND (ProcFlags & %s) != 0"
                params.append(parse_mask(proc_flags))
            if has_ppm:
                query += " AND ProcsPerMinute > 0"

            rows = execute_query(f"{query} LIMIT {min(limit, 100)}", "world", tuple(params))
            if not rows:
                return json.dumps({"message": "No proc entries found matching criteria"})
            return json.dumps({
                "count": len(rows),
                "procs": [{
                    "SpellId": row["SpellId"],
                    "SpellFamily": get_spell_family_name(row["SpellFamilyName"]),
                    "ProcFlags": hex(row["ProcFlags"]),
                    "Chance": row["Chance"],
                    "PPM": row["ProcsPerMinute"],
                    "Cooldown": row["Cooldown"],
                    "Charges": row["Charges"],
                } for row in rows]
            }, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def explain_proc_flags(
        proc_flags: Optional[int | str] = None,
        hit_mask: Optional[int | str] = None,
        spell_type_mask: Optional[int | str] = None,
        spell_phase_mask: Optional[int | str] = None,
        attributes_mask: Optional[int | str] = None
    ) -> str:
        """Decode proc bitmask values (numbers or hex text like "0x14"). Without a value: all flags, spell families and the fields of the spell_proc table."""
        try:
            masks = {
                "ProcFlags": (proc_flags, decode_proc_flags),
                "HitMask": (hit_mask, decode_proc_hit),
                "SpellTypeMask": (spell_type_mask, decode_proc_spell_type),
                "SpellPhaseMask": (spell_phase_mask, decode_proc_spell_phase),
                "AttributesMask": (attributes_mask, decode_proc_attributes),
            }
            result = {}
            for name, (mask, decode) in masks.items():
                if mask is not None:
                    value = parse_mask(mask)
                    result[name] = {"value": hex(value), "decoded": decode(value)}
            return json.dumps(result or _reference())
        except ValueError as e:
            return json.dumps({"error": str(e)})
