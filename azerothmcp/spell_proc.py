#!/usr/bin/env python3
"""Lookup in the spell_proc table"""

from .data.proc_types import (
    decode_proc_attributes, decode_proc_flags, decode_proc_hit, decode_proc_spell_phase, decode_proc_spell_type,
    decode_school_mask, get_spell_family_name,
)
from .db import execute_query


def find_spell_proc(spell_id: int) -> list[dict]:
    """The spell_proc row that the core uses for this spell, as a list of one or none.

    A negative SpellId is the first rank of a spell and covers all of its ranks.
    """
    return execute_query(
        """SELECT * FROM spell_proc
           WHERE SpellId = %s
              OR SpellId = -COALESCE((SELECT CAST(first_spell_id AS SIGNED) FROM spell_ranks WHERE spell_id = %s), %s)
           ORDER BY SpellId DESC LIMIT 1""",
        "world",
        (spell_id, abs(spell_id), abs(spell_id))
    )


def decode_spell_proc(row: dict) -> dict:
    """The row with names for its bitmasks."""
    return row | {"_decoded": {
        "ProcFlags": decode_proc_flags(row["ProcFlags"]),
        "SpellTypeMask": decode_proc_spell_type(row["SpellTypeMask"]),
        "SpellPhaseMask": decode_proc_spell_phase(row["SpellPhaseMask"]),
        "HitMask": decode_proc_hit(row["HitMask"]),
        "AttributesMask": decode_proc_attributes(row["AttributesMask"]),
        "SchoolMask": decode_school_mask(row["SchoolMask"]),
        "SpellFamilyName": get_spell_family_name(row["SpellFamilyName"]),
    }}


def find_issues(row: dict | None) -> list[dict]:
    """Common problems in a spell_proc row, with hints to fix them."""
    if row is None:
        return [_issue("INFO", "No proc configuration found in database",
                       "Spell uses default DBC data. Add to spell_proc for custom behavior.")]

    chance, ppm, cooldown = row["Chance"], row["ProcsPerMinute"], row["Cooldown"]
    issues = []
    if row["ProcFlags"] == 0:
        issues.append(_issue("INFO", "ProcFlags is 0 - proc will use DBC default flags",
                             "Set ProcFlags only if the DBC flags are wrong"))
    if chance == 0 and ppm == 0:
        issues.append(_issue("INFO", "Both Chance and ProcsPerMinute are 0",
                             "Uses DBC chance. Set Chance (0-100) or PPM for custom rate."))
    if chance > 100:
        issues.append(_issue("ERROR", f"Chance ({chance}) exceeds 100%", "Chance should be 0-100"))
    if ppm > 0 and chance > 0:
        issues.append(_issue("WARNING", "Both PPM and Chance are set",
                             "PPM takes precedence - Chance is ignored when PPM > 0"))
    if cooldown < 0:
        issues.append(_issue("ERROR", f"Cooldown ({cooldown}) is negative", "Cooldown should be >= 0 milliseconds"))
    if any(row[f"SpellFamilyMask{number}"] for number in range(3)) and row["SpellFamilyName"] == 0:
        issues.append(_issue("WARNING", "SpellFamilyMask set but SpellFamilyName is 0 (GENERIC)",
                             "SpellFamilyMask usually needs matching SpellFamilyName"))
    return issues


def _issue(severity: str, issue: str, fix_hint: str) -> dict:
    return {"severity": severity, "issue": issue, "fix_hint": fix_hint}
