"""Spell tools: all data of a spell with its procs, search, and names"""

import json
from collections import Counter
from functools import lru_cache
from typing import Optional

from ..data.proc_types import PROC_FLAGS, decode_proc_flags, decode_school_mask, get_spell_family_name, parse_mask
from ..sai_comment_generator import keira_spell_names
from ..spell_proc import decode_spell_proc, find_issues, find_spell_proc
from ..spells import ATTRIBUTES, Spell, load_spells, read_spell

EFFECT_COLUMNS = {
    "Effect": "Effect", "DieSides": "EffectDieSides", "BasePoints": "EffectBasePoints", "Mechanic": "EffectMechanic",
    "TargetA": "ImplicitTargetA", "TargetB": "ImplicitTargetB", "RadiusIndex": "EffectRadiusIndex",
    "AuraName": "EffectAura", "Amplitude": "EffectAuraPeriod", "MiscValue": "EffectMiscValue",
    "MiscValueB": "EffectMiscValueB", "TriggerSpell": "EffectTriggerSpell",
}


@lru_cache(maxsize=1)
def _lower_keira_names() -> dict[int, str]:
    return {spell_id: name.lower() for spell_id, name in keira_spell_names().items()}


def _effects(row: dict) -> list[dict]:
    """The effects up to the last used one, so that their position stays the effect number."""
    effects = [{name: row[column][number] for name, column in EFFECT_COLUMNS.items()}
               | {"SpellClassMask": row[f"EffectSpellClassMask{'ABC'[number]}"]} for number in range(3)]
    while effects and not any(any(value) if isinstance(value, list) else value for value in effects[-1].values()):
        effects.pop()
    return effects


def _describe(row: dict) -> dict:
    """The important values of a spell, with the names that the core uses."""
    return {
        "Id": row["ID"], "Name": row["Name_Lang"], "Rank": row["NameSubtext_Lang"],
        "Description": row["Description_Lang"], "AuraDescription": row["AuraDescription_Lang"],
        "Category": row["Category"], "Dispel": row["DispelType"], "Mechanic": row["Mechanic"],
        **{f"AttributesEx{number}" if number > 1 else name: hex(row[name]) for number, name in enumerate(ATTRIBUTES)},
        "CastingTimeIndex": row["CastingTimeIndex"], "RecoveryTime": row["RecoveryTime"],
        "CategoryRecoveryTime": row["CategoryRecoveryTime"],
        "ProcFlags": hex(row["ProcTypeMask"]), "ProcChance": row["ProcChance"], "ProcCharges": row["ProcCharges"],
        "MaxLevel": row["MaxLevel"], "BaseLevel": row["BaseLevel"], "SpellLevel": row["SpellLevel"],
        "DurationIndex": row["DurationIndex"], "PowerType": row["PowerType"], "ManaCost": row["ManaCost"],
        "RangeIndex": row["RangeIndex"], "Speed": row["Speed"], "ModalNextSpell": row["ModalNextSpell"],
        "StackAmount": row["CumulativeAura"],
        "Effects": _effects(row),
        "SpellFamilyName": row["SpellClassSet"], "SpellFamilyFlags": row["SpellClassMask"],
        "MaxAffectedTargets": row["MaxTargets"], "DmgClass": row["DefenseType"], "SchoolMask": row["SchoolMask"],
        "_decoded_ProcFlags": decode_proc_flags(row["ProcTypeMask"]),
        "_decoded_SchoolMask": decode_school_mask(row["SchoolMask"]),
        "_SpellFamilyNameStr": get_spell_family_name(row["SpellClassSet"]),
    }


def _proc_info(spell_id: int, dbc_flags: int | None) -> dict:
    """What the core uses for the procs of a spell, and problems in it."""
    rows = find_spell_proc(spell_id)
    info = {
        "using": "spell_proc (overrides DBC)" if rows else "DBC defaults",
        "spell_proc": decode_spell_proc(rows[0]) if rows else None,
        "issues": find_issues(rows[0] if rows else None),
    }
    if rows and dbc_flags is not None and rows[0]["ProcFlags"] not in (0, dbc_flags):
        info["note"] = "spell_proc ProcFlags differ from DBC - spell_proc values are used"
    return info


def _statistics(spells: list[Spell]) -> dict:
    families = Counter(get_spell_family_name(spell.family) for spell in spells)
    flags = Counter(info["name"] for spell in spells if spell.proc_flags
                    for flag, info in PROC_FLAGS.items() if spell.proc_flags & flag)
    return {
        "total_spells": len(spells),
        "spells_with_proc_flags": sum(1 for spell in spells if spell.proc_flags),
        "spells_by_family": dict(families.most_common()),
        "proc_flag_usage": dict(flags.most_common()),
    }


def register_spell_tools(mcp):
    """Register the spell tools with the MCP server."""

    @mcp.tool()
    def get_spell(spell_id: int) -> str:
        """Everything about one spell as the server uses it: effects, school, family, procs (with spell_proc settings and their issues) and the Keira3 name. Empty effects at the end are left out. get_dbc_row('Spell', id) has every raw column."""
        try:
            result = {}
            row = None
            # A negative ID in spell_proc covers all ranks of the spell
            dbc_id = abs(spell_id)
            try:
                if spell := read_spell(dbc_id):
                    row = spell.pop("row")
                    result = _describe(row) | {f"_{name}": value for name, value in spell.items()}
                else:
                    result["error"] = f"Spell {dbc_id} not found in Spell.dbc and spell_dbc"
            except (OSError, ValueError) as e:
                result["error"] = f"Spell.dbc not readable: {e}"

            keira_name = keira_spell_names().get(dbc_id)
            if keira_name and (row is None or keira_name != row["Name_Lang"]):
                result["Keira3Name"] = keira_name
            try:
                result["proc"] = _proc_info(spell_id, row["ProcTypeMask"] if row else None)
            except Exception as e:
                result["proc"] = {"error": str(e)}
            return json.dumps(result, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_spells(
        name: str = "",
        family: Optional[int] = None,
        proc_flags: int | str = "",
        attribute: str = "",
        family_mask: str = "",
        school_mask: int | str = "",
        aura_type: Optional[int] = None,
        custom_only: bool = False,
        statistics: bool = False,
        limit: int = 50,
    ) -> str:
        """Search all spells of the server, all given filters must match. name: part of the name, a number also finds the spell with this ID. family: 3=Mage, 4=Warrior, ... proc_flags: any of these bits ('0x40000'), or 'any'. attribute: 'N:0xMASK' with all bits, N=0-7 for Attributes, AttributesEx, Ex2... family_mask: up to 3 masks, any bit ('0x67,0x3800002,0x0'). school_mask: any bit. aura_type: e.g. 42. custom_only: only spells from the spell_dbc table. statistics: count the matches per family and proc flag instead."""
        try:
            checks = []
            result = {}
            shown = {}

            keira_names = {}
            if name:
                wanted = name.lower()
                wanted_id = int(name) if name.isdecimal() else None
                keira_names = _lower_keira_names()
                checks.append(lambda s: wanted in s.name.lower() or wanted in keira_names.get(s.id, "")
                              or s.id == wanted_id)
            if family is not None:
                checks.append(lambda s: s.family == family)
            if proc_flags:
                flags = -1 if str(proc_flags).strip().lower() == "any" else parse_mask(proc_flags)
                checks.append(lambda s: s.proc_flags & flags)
            if attribute:
                number, _, mask = attribute.partition(":")
                if not mask or not number.strip().isdigit() or int(number) >= len(ATTRIBUTES):
                    raise ValueError("attribute has the form N:0xMASK with N from 0 to 7, for example 3:0x80000")
                number, mask = int(number), parse_mask(mask)
                checks.append(lambda s: s.attributes[number] & mask == mask)
                field = "Attributes" if not number else f"AttributesEx{number if number > 1 else ''}"
                shown[field] = lambda s: hex(s.attributes[number])
            if family_mask:
                masks = [parse_mask(part) for part in family_mask.split(",")]
                checks.append(lambda s: any(have & want for have, want in zip(s.family_flags, masks)))
                shown["SpellFamilyFlags"] = lambda s: s.family_flags
            if school_mask:
                schools = parse_mask(school_mask)
                checks.append(lambda s: s.school_mask & schools)
            if family_mask or school_mask:
                shown["SchoolMask"] = lambda s: s.school_mask
            if aura_type is not None:
                checks.append(lambda s: aura_type in s.auras)
                shown["matching_effects"] = lambda s: [i for i, aura in enumerate(s.auras) if aura == aura_type]
            if custom_only:
                checks.append(lambda s: s.from_database)
            if not checks and not statistics:
                raise ValueError("Give at least one filter, or statistics=True")

            spells, note = load_spells()
            found = list(spells.values())
            for check in checks:
                found = [spell for spell in found if check(spell)]
            if name:
                found.sort(key=lambda spell: spell.id != wanted_id)
            if note:
                result["note"] = note
            if statistics:
                return json.dumps(result | _statistics(found))

            result["count"] = len(found)
            result["spells"] = []
            for spell in found[:max(limit, 0)]:
                entry = {
                    "Id": spell.id, "Name": spell.name, "Rank": spell.rank,
                    "Family": get_spell_family_name(spell.family), "ProcFlags": hex(spell.proc_flags),
                    "ProcChance": spell.proc_chance, "ProcCharges": spell.proc_charges,
                } | {field: value(spell) for field, value in shown.items()}
                if spell.from_database:
                    entry["_source"] = "database"
                result["spells"].append(entry)

            if name and len(checks) == 1:
                only_keira = {i: keira_spell_names()[i] for i, other in keira_names.items()
                              if i not in spells and (wanted in other or i == wanted_id)}
                if only_keira:
                    result["only_in_keira3"] = only_keira
            return json.dumps(result)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def get_spell_names(spell_ids: int | str) -> str:
        """Names of one or more spells (comma-separated IDs), and the Keira3 names where they differ."""
        try:
            ids = [int(part) for part in str(spell_ids).split(",") if part.strip().isdecimal()]
            if not ids:
                raise ValueError("No valid spell IDs provided")
            result = {}
            try:
                spells, note = load_spells()
            except (OSError, ValueError) as e:
                spells, note = {}, f"Spell.dbc not readable, only Keira3 names: {e}"
            if note:
                result["note"] = note
            keira_names = keira_spell_names()
            result["names"] = {i: spells[i].name for i in ids if i in spells}
            result["keira3_names"] = {i: keira_names[i] for i in ids
                                      if i in keira_names and keira_names[i] != result["names"].get(i)}
            result["unknown"] = [i for i in ids if i not in spells and i not in keira_names]
            return json.dumps({key: value for key, value in result.items() if value or key == "names"})
        except Exception as e:
            return json.dumps({"error": str(e)})
