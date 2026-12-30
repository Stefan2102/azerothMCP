"""Tools for all DBC files, with the rows as the server uses them"""

import json
import operator
import re

from ..config import DBC_PATH
from ..dbc_file import DbcFile, count_rows, dbc_paths, open_dbc, table_key
from ..dbc_overrides import count_database_rows, database_rows, merge, read_row, show

COMPARE = {
    "=": operator.eq, "!=": operator.ne, ">=": operator.ge, "<=": operator.le,
    ">": operator.gt, "<": operator.lt, "&": lambda value, mask: value & mask != 0,
}
SHOW_ALL_UP_TO = 12  # columns


def _parse_filter(dbc: DbcFile, text: str):
    """'MapID>=530' as column and check function."""
    match = re.fullmatch(r"\s*(\w+)\s*(!=|>=|<=|=|>|<|&)\s*(.+?)\s*", text)
    if not match:
        raise ValueError(f"Cannot read filter '{text}', use for example MapID=571 or Flags&0x10")
    name, sign, wanted = match.groups()
    column = dbc.column(name)
    compare = COMPARE[sign]
    if column.type in ("text", "loc"):
        if sign not in ("=", "!="):
            raise ValueError(f"{column.name} is a text, use = or != or the text parameter")
        wanted = wanted.lower()
        if sign == "!=":
            return column, lambda parts: all(part.lower() != wanted for part in parts)
        return column, lambda parts: any(part.lower() == wanted for part in parts)
    numbers = {float(part) if column.type == "float" else int(part, 0) for part in wanted.split("|")}
    if sign == "!=":
        return column, lambda parts: numbers.isdisjoint(parts)
    if sign == "=":
        return column, lambda parts: not numbers.isdisjoint(parts)
    if len(numbers) > 1:
        raise ValueError(f"'{text}': a list of values works only with = and !=")
    number = numbers.pop()
    return column, lambda parts: any(compare(part, number) for part in parts)


def _short(row: dict) -> dict:
    """The row without the empty values at the end of its lists. Most lists of a DBC file are only partly used."""
    result = {}
    for name, value in row.items():
        if isinstance(value, list):
            used = max((number for number, part in enumerate(value, 1) if part), default=0)
            value = value[:used]
        result[name] = value
    return result


def register_dbc_table_tools(mcp):
    """Register the tools for all DBC files with the MCP server."""

    @mcp.tool()
    def list_dbc_tables(name: str = "") -> str:
        """List DBC files with row counts (name filters them). An exact name, e.g. 'AreaTable', shows its columns."""
        try:
            paths = dbc_paths()
            wanted = table_key(name)
            if wanted in paths:
                dbc = open_dbc(wanted)
                return json.dumps({
                    "table": dbc.name, "rows": dbc.row_count, "database_rows": count_database_rows(dbc),
                    "columns": {c.name: c.type + (f"[{c.count}]" if c.count > 1 else "")
                                for c in dbc.columns if not c.hidden},
                })
            tables = {path.stem: count_rows(path) for key, path in paths.items() if wanted in key}
            return json.dumps({"folder": str(DBC_PATH), "count": len(tables), "rows_per_table": tables})
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def get_dbc_row(table: str, row_id: int) -> str:
        """Get one row of any DBC file by ID, as the server uses it (rows in the *_dbc database tables win). Lists end at their last value that is not 0 or empty."""
        try:
            dbc = open_dbc(table)
            row = read_row(dbc, row_id)
            if not row:
                raise ValueError(f"{dbc.name} has no row {row_id}")
            return json.dumps({"table": dbc.name} | {
                name: _short(value) if isinstance(value, dict) else value for name, value in row.items()})
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_dbc(table: str, text: str = "", filters: str = "", columns: str = "", limit: int = 20) -> str:
        """Search any DBC file, as the server uses it. text: part of any text column. filters: comma-separated, all must match, e.g. 'MapID=571, MinLevel>=60, Flags&0x10' (also != <= > <). 'ID=133|116|686' finds any of several numbers. columns: comma-separated columns to show. Lists end at their last value that is not 0 or empty."""
        try:
            dbc = open_dbc(table)
            checks = [_parse_filter(dbc, part) for part in filters.split(",") if part.strip()]
            visible = [c for c in dbc.columns if not c.hidden]
            texts = [c for c in visible if c.type in ("text", "loc")]
            if text and not texts:
                raise ValueError(f"{dbc.name} has no text columns, use filters")

            if columns.strip():
                shown = [dbc.column(part) for part in columns.split(",") if part.strip()]
            elif len(visible) <= SHOW_ALL_UP_TO:
                shown = visible
            else:
                shown = texts + [column for column, _ in checks]
            id_column = dbc.columns[0]
            in_file_order = lambda wanted: [c for c in dbc.columns if c in wanted or c == id_column]
            shown = in_file_order(shown)

            searched = texts if text else []
            read = in_file_order([*searched, *(column for column, _ in checks)])
            position = {column: number for number, column in enumerate(read)}
            text = text.lower()

            def matches(row: list[list]) -> bool:
                return all(check(row[position[column]]) for column, check in checks) and (
                    not text or any(text in part.lower() for column in searched for part in row[position[column]]))

            changes = database_rows(dbc, read)
            found = []
            for row in dbc.rows(read):
                row_id = row[0][0]
                change = changes.pop(row_id, None)
                if matches(merge(read, row, change) if change else row):
                    found.append(row_id)
            found += [row_id for row_id, change in changes.items() if matches(merge(read, None, change))]

            first = found[:max(limit, 0)]
            changes = database_rows(dbc, shown, first) if first else {}
            rows = []
            for row_id in first:
                row = dbc.row(row_id, shown)
                if row_id in changes:
                    rows.append({**_short(show(shown, merge(shown, row, changes[row_id]))), "_source": "database"})
                else:
                    rows.append(_short(show(shown, row)))
            return json.dumps({"table": dbc.name, "count": len(found), "rows": rows})
        except Exception as e:
            return json.dumps({"error": str(e)})
