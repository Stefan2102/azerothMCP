"""Reader for all client .dbc files, with the column names and types from data/dbc_tables.json"""

import json
import re
import struct
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

from .config import DBC_PATH

HEADER = struct.Struct("<4s4I")
FLOAT = struct.Struct("<f")
LOCALES = 16

# "row" is a number the server gives to rows of files without an ID, it is not stored in the file
STRUCT_CODES = {"row": "", "int": "i", "uint": "I", "ulong": "Q", "float": "f", "byte": "B", "bool": "B", "text": "I",
                "loc": f"{LOCALES}I4x"}


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    count: int = 1

    @classmethod
    def parse(cls, name: str, definition: str) -> "Column":
        kind, count = re.fullmatch(r"(\w+?)(?:\[(\d+)\])?", definition).groups()
        return cls(name, kind, int(count or 1))

    @property
    def struct_code(self) -> str:
        return STRUCT_CODES[self.type] * self.count

    @property
    def hidden(self) -> bool:
        return self.name.startswith("_")

    def value(self, parts: list):
        """The value to show, from the single parts that the file stores for this column."""
        if self.type == "loc":
            # A client has one language, its text is in only one of the slots
            return next(filter(None, parts), "")
        return parts[0] if self.count == 1 else parts


@lru_cache(maxsize=1)
def _definitions() -> dict[str, tuple[str, list[Column]]]:
    path = Path(__file__).parent / "data" / "dbc_tables.json"
    tables = json.loads(path.read_text(encoding="utf-8"))
    return {name.lower(): (name, [Column.parse(*column) for column in columns.items()])
            for name, columns in tables.items()}


def _shorten(number: float) -> float:
    """The shortest number that the file stores as the same 4 bytes: 0.1 and not 0.10000000149011612."""
    for digits in (7, 8):
        short = float(f"{number:.{digits}g}")
        if FLOAT.unpack(FLOAT.pack(short))[0] == number:
            return short
    return float(f"{number:.9g}")


class DbcFile:
    """One .dbc file. The first column of every table is the ID."""

    def __init__(self, path: Path, name: str, columns: list[Column]):
        self.name = name
        self.columns = columns
        data = path.read_bytes()
        if not data:
            self.row_count, self._rows, self._text = 0, b"", b""
            return
        magic, self.row_count, _, row_size, _ = HEADER.unpack_from(data)
        if magic != b"WDBC":
            raise ValueError(f"{path.name} is not a DBC file")
        expected = struct.calcsize("<" + "".join(c.struct_code for c in columns))
        if row_size != expected:
            raise ValueError(f"{path.name} has {row_size} bytes per row, the 3.3.5a layout has {expected}")
        text_start = HEADER.size + self.row_count * row_size
        self._rows = data[HEADER.size:text_start]
        self._text = data[text_start:]

    def column(self, name: str) -> Column:
        wanted = name.strip().lower().replace("_", "")
        for column in self.columns:
            if not column.hidden and column.name.lower().replace("_", "") == wanted:
                return column
        names = ", ".join(c.name for c in self.columns if not c.hidden)
        raise ValueError(f"{self.name} has no column '{name.strip()}'. Columns: {names}")

    @cached_property
    def _row_numbers(self) -> dict[int, int]:
        id_column = self.columns[0]
        return {row[0][0]: number for number, row in enumerate(self.rows([id_column]))}

    def row(self, row_id: int, columns: list[Column]) -> list[list] | None:
        """The parts of the given columns, for one row."""
        number = self._row_numbers.get(row_id)
        if number is None:
            return None
        layout = self._layout(columns)
        return self._parts(columns, layout.unpack_from(self._rows, number * layout.size), number)

    def rows(self, columns: list[Column]):
        """The parts of the given columns, for every row."""
        if self.row_count:
            for number, values in enumerate(self._layout(columns).iter_unpack(self._rows)):
                yield self._parts(columns, values, number)

    def _layout(self, wanted: list[Column]) -> struct.Struct:
        return struct.Struct("<" + "".join(
            c.struct_code if c in wanted else f"{struct.calcsize('<' + c.struct_code)}x" for c in self.columns))

    def _parts(self, columns: list[Column], values: tuple, number: int) -> list[list]:
        """columns must be in the order of the file."""
        result = []
        position = 0
        for column in columns:
            if column.type == "row":
                result.append([number])
                continue
            size = LOCALES if column.type == "loc" else column.count
            parts = list(values[position:position + size])
            position += size
            if column.type in ("text", "loc"):
                parts = [self._read_text(offset) if offset else "" for offset in parts]
            elif column.type == "float":
                parts = [_shorten(part) for part in parts]
            result.append(parts)
        return result

    def _read_text(self, offset: int) -> str:
        return self._text[offset:self._text.index(b"\0", offset)].decode("utf-8", "replace")


@lru_cache(maxsize=8)
def _load(path: Path, name: str, modified: int) -> DbcFile:
    return DbcFile(path, name, _definitions()[name.lower()][1])


def table_key(table: str) -> str:
    """'AreaTable', 'AreaTable.dbc' and 'areatable_dbc' are the same table."""
    return re.sub(r"[._]dbc$", "", table.strip().lower())


def dbc_paths() -> dict[str, Path]:
    """All .dbc files of the server, by lower case table name."""
    if not DBC_PATH.is_dir():
        raise FileNotFoundError(f"DBC folder not found: {DBC_PATH}, set DBC_PATH in .env")
    return {path.stem.lower(): path for path in sorted(DBC_PATH.iterdir()) if path.suffix.lower() == ".dbc"}


def count_rows(path: Path) -> int:
    with path.open("rb") as file:
        header = file.read(HEADER.size)
    return HEADER.unpack(header)[1] if len(header) == HEADER.size else 0


def open_dbc(table: str) -> DbcFile:
    key = table_key(table)
    path = dbc_paths().get(key)
    if path is None:
        raise ValueError(f"No file {table} in {DBC_PATH}")
    if key not in _definitions():
        raise ValueError(f"{path.name} is not a known 3.3.5a table")
    # An edited file is read again
    return _load(path, _definitions()[key][0], path.stat().st_mtime_ns)
