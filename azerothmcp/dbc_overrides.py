"""Rows of the *_dbc tables in the world database, which replace or extend the .dbc files on the server"""

import time
from datetime import datetime
from typing import NamedTuple

from .db import execute_query
from .dbc_file import LOCALES, Column, DbcFile

INTEGER_BITS = {"int": 32, "uint": 32, "byte": 8, "bool": 8}


def _database_columns(table: str) -> list[str]:
    rows = execute_query(
        "SELECT COLUMN_NAME AS name FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s ORDER BY ORDINAL_POSITION", "world", (table,))
    return [row["name"] for row in rows]


def _fields(dbc: DbcFile) -> dict[Column, list[str]]:
    """The database columns of every file column, empty without a database table."""
    table = f"{dbc.name.lower()}_dbc"
    names = _database_columns(table)
    if names and len(names) != sum(map(_width, dbc.columns)):
        raise ValueError(f"The database table {table} has other columns than {dbc.name}.dbc")
    # The server matches the columns by position, some names differ
    fields = {}
    position = 0
    for column in dbc.columns if names else []:
        fields[column] = names[position:position + _width(column)]
        position += _width(column)
    return fields


def _width(column: Column) -> int:
    """How many database columns hold this column."""
    if column.type == "loc":
        return LOCALES + 1  # one per language and the language mask
    return column.count * (2 if column.type == "ulong" else 1)


def _parts(column: Column, values: list) -> list:
    """Database values in the form that DbcFile uses. None means that the database does not set the value."""
    if column.type == "loc":
        return [value or None for value in values[:LOCALES]]
    if column.type == "text":
        return [value or None for value in values]
    if column.type == "ulong":
        pairs = zip(values[::2], values[1::2])
        return [None if low is None else (low % 2**32) + ((high or 0) % 2**32 << 32) for low, high in pairs]
    if column.type not in INTEGER_BITS:
        return values
    # The database and the file can disagree on signed and unsigned
    size = 2 ** INTEGER_BITS[column.type]
    offset = size // 2 if column.type == "int" else 0
    return [None if value is None else (value + offset) % size - offset for value in values]


def count_database_rows(dbc: DbcFile) -> int:
    table = f"{dbc.name.lower()}_dbc"
    if not _database_columns(table):
        return 0
    return execute_query(f"SELECT COUNT(*) AS n FROM `{table}`")[0]["n"]


def database_rows(dbc: DbcFile, columns: list[Column], row_ids: list[int] = None) -> dict[int, list[list]]:
    """Database rows by ID, with the parts of the given columns. The first one must be the ID."""
    fields = _fields(dbc)
    if not fields:
        return {}

    selected = ", ".join(f"`{name}`" for column in columns for name in fields[column])
    # The server skips negative IDs
    condition = "ID >= 0"
    if row_ids:
        condition += f" AND ID IN ({', '.join(['%s'] * len(row_ids))})"
    rows = execute_query(f"SELECT {selected} FROM `{dbc.name.lower()}_dbc` WHERE {condition}", "world", tuple(row_ids or ()))
    return {row["ID"]: [_parts(column, [row[name] for name in fields[column]]) for column in columns] for row in rows}


class LastChange(NamedTuple):
    """When the database table of a file changed last, as far as the database server remembers it."""
    updated: datetime | None
    created: datetime | None
    server_start: float

    def is_same(self, other: "LastChange | None") -> bool:
        # The server gives its age in full seconds, so the calculated start varies a little.
        # The start matters because a restart makes the server forget the time of the last change.
        return (other is not None and self[:2] == other[:2]
                and abs(self.server_start - other.server_start) < 2)


def last_change(dbc: DbcFile) -> LastChange | None:
    """The fastest way to notice a change, or None when only database_version can tell."""
    uptime = execute_query("SHOW GLOBAL STATUS LIKE 'Uptime'")
    server_start = time.time() - int(uptime[0]["Value"])
    # Without the hint the server answers with values that can be a day old
    rows = execute_query(
        "SELECT /*+ SET_VAR(information_schema_stats_expiry = 0) */ UPDATE_TIME AS updated, CREATE_TIME AS created, "
        "UPDATE_TIME > NOW() - INTERVAL 3 SECOND AS is_recent "
        "FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
        "world", (f"{dbc.name.lower()}_dbc",))
    # The time has full seconds, so another change could follow within the same second
    if not rows or rows[0]["is_recent"]:
        return None
    return LastChange(rows[0]["updated"], rows[0]["created"], server_start)


def database_version(dbc: DbcFile, columns: list[Column]) -> tuple | None:
    """Changes when the database rows change, faster than reading them."""
    fields = _fields(dbc)
    if not fields:
        return None
    values = ", ".join(f"COALESCE(`{name}`, '')" for column in columns for name in fields[column])
    row = execute_query(f"SELECT COUNT(*) AS n, SUM(CRC32(CONCAT_WS('|', {values}))) AS total "
                        f"FROM `{dbc.name.lower()}_dbc`")[0]
    return row["n"], row["total"]


def merge(columns: list[Column], file_row: list[list] | None, database_row: list[list]) -> list[list]:
    """The row as the server uses it: values that the database does not set come from the file."""
    if file_row is None:
        file_row = [["" if column.type in ("text", "loc") else 0] * len(parts)
                    for column, parts in zip(columns, database_row)]
    return [[old if new is None else new for old, new in zip(old_parts, new_parts)]
            for old_parts, new_parts in zip(file_row, database_row)]


def show(columns: list[Column], row: list[list]) -> dict:
    return {c.name: c.value(parts) for c, parts in zip(columns, row) if not c.hidden}


def read_row(dbc: DbcFile, row_id: int) -> dict | None:
    """One row as the server uses it, with its source and the file values that the database replaces."""
    row = dbc.row(row_id, dbc.columns)
    changes = database_rows(dbc, dbc.columns, [row_id]).get(row_id)
    if changes is None:
        return None if row is None else {"source": "file", "row": show(dbc.columns, row)}
    merged = show(dbc.columns, merge(dbc.columns, row, changes))
    result = {"source": "database", "row": merged}
    if row is not None:
        result["different_in_file"] = {
            name: value for name, value in show(dbc.columns, row).items() if value != merged[name]}
    return result
