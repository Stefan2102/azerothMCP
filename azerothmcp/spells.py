"""All spells as the server uses them: Spell.dbc together with the spell_dbc table of the world database"""

import threading
from typing import NamedTuple

from .dbc_file import DbcFile, open_dbc
from .dbc_overrides import LastChange, database_rows, database_version, last_change, merge, read_row, show

ATTRIBUTES = ("Attributes", "AttributesEx", "AttributesExB", "AttributesExC", "AttributesExD", "AttributesExE",
              "AttributesExF", "AttributesExG")


class Spell(NamedTuple):
    """The part of a spell that searches need."""
    id: int
    name: str
    rank: str
    attributes: list[int]
    proc_flags: int
    proc_chance: int
    proc_charges: int
    auras: list[int]
    family: int
    family_flags: list[int]
    school_mask: int
    from_database: bool


class Spells(NamedTuple):
    by_id: dict[int, Spell]
    note: str = ""


class Loaded(NamedTuple):
    dbc: DbcFile
    change: LastChange | None
    version: tuple | None
    spells: dict[int, Spell]


SEARCH_COLUMNS = ("ID", *ATTRIBUTES, "ProcTypeMask", "ProcChance", "ProcCharges", "EffectAura", "Name_Lang",
                  "NameSubtext_Lang", "SpellClassSet", "SpellClassMask", "SchoolMask")

_lock = threading.Lock()
_loaded: Loaded | None = None


def _spell(columns: list, row: list[list], from_database: bool) -> Spell:
    values = show(columns, row)
    return Spell(
        values["ID"], values["Name_Lang"], values["NameSubtext_Lang"], [values[name] for name in ATTRIBUTES],
        values["ProcTypeMask"], values["ProcChance"], values["ProcCharges"], values["EffectAura"],
        values["SpellClassSet"], values["SpellClassMask"], values["SchoolMask"], from_database)


def _read(dbc: DbcFile, columns: list, with_database: bool) -> dict[int, Spell]:
    changes = database_rows(dbc, columns) if with_database else {}
    spells = {}
    for row in dbc.rows(columns):
        change = changes.pop(row[0][0], None)
        spells[row[0][0]] = _spell(columns, merge(columns, row, change) if change else row, change is not None)
    for spell_id, change in changes.items():
        spells[spell_id] = _spell(columns, merge(columns, None, change), True)
    return spells


def load_spells() -> Spells:
    """The spells stay in memory, and are read again when the file or the database table changes."""
    global _loaded
    dbc = open_dbc("Spell")
    columns = [column for column in dbc.columns if column.name in SEARCH_COLUMNS]
    note = ""
    # Tools run in parallel threads, one of them reads the spells and the others wait
    with _lock:
        known = _loaded if _loaded and _loaded.dbc is dbc else None
        try:
            # Read before the rows: a change in between is then found by the next call
            change = last_change(dbc)
            if known and change and change.is_same(known.change):
                return Spells(known.spells)
            version = database_version(dbc, columns)
        except Exception as e:
            # The file alone is still useful while the database is off
            change = version = None
            note = f"Only Spell.dbc, without the spell_dbc table: {e}"
        if known and known.version == version:
            spells = known.spells
        else:
            spells = _read(dbc, columns, version is not None)
        _loaded = Loaded(dbc, change, version, spells)
        return Spells(spells, note)


def read_spell(spell_id: int) -> dict | None:
    """All values of one spell."""
    dbc = open_dbc("Spell")
    try:
        found = read_row(dbc, spell_id)
    except Exception as e:
        row = dbc.row(spell_id, dbc.columns)
        found = row and {"source": "file", "row": show(dbc.columns, row),
                         "note": f"Only Spell.dbc, without the spell_dbc table: {e}"}
    return found or None
