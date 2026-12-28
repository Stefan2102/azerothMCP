#!/usr/bin/env python3
"""AzerothCore source code tools"""

import json
import os
import re
from pathlib import Path

from ..config import AZEROTHCORE_SRC_PATH
from ..safe_path import path_inside

SOURCE_SUFFIXES = (".cpp", ".h", ".hpp", ".c", ".cc")


def _source_files(path: Path):
    if path.is_file():
        yield path
        return
    for folder, subfolders, files in os.walk(path):
        subfolders[:] = sorted(d for d in subfolders if d != ".git")
        for name in sorted(files):
            if name.endswith(SOURCE_SUFFIXES):
                yield Path(folder) / name


def _matching_blocks(lines: list[str], regex: re.Pattern, context: int):
    """Line ranges around the matches; neighbours that touch are joined."""
    block = None
    for i, line in enumerate(lines):
        if not regex.search(line):
            continue
        start, end = max(0, i - context), min(len(lines), i + context + 1)
        if block and start <= block[1]:
            block = (block[0], end)
        else:
            if block:
                yield block
            block = (start, end)
    if block:
        yield block


def register_source_tools(mcp):
    """Register source code-related tools."""

    @mcp.tool()
    def search_azerothcore_source(pattern: str, path_filter: str = None, context_lines: int = 3, max_results: int = 50) -> str:
        """Search AzerothCore C++ source code for a regular expression (case-insensitive)."""
        if not AZEROTHCORE_SRC_PATH.exists():
            return json.dumps({"error": "AzerothCore source path not configured"})

        try:
            regex = re.compile(pattern, re.IGNORECASE)
            # Most files have no match: one search over the whole text is faster than one per line
            whole_file = re.compile(pattern, re.IGNORECASE | re.MULTILINE)
            search_path = path_inside(AZEROTHCORE_SRC_PATH, path_filter or ".")
            if search_path is None:
                return json.dumps({"error": "Path traversal not allowed"})
            if not search_path.exists():
                return json.dumps({"error": f"Path not found: {path_filter}"})

            root = AZEROTHCORE_SRC_PATH.resolve()
            output_lines = []
            for file in _source_files(search_path):
                text = file.read_text(encoding="utf-8", errors="replace")
                if not whole_file.search(text):
                    continue
                lines = text.splitlines()
                name = file.relative_to(root).as_posix()
                for start, end in _matching_blocks(lines, regex, max(0, context_lines)):
                    if output_lines and context_lines > 0:
                        output_lines.append("--")
                    output_lines += [f"{name}:{n + 1}: {lines[n]}" for n in range(start, end)]
                if len(output_lines) > max_results:
                    break

            return json.dumps({
                "matches": output_lines[:max_results],
                "truncated": len(output_lines) > max_results
            })
        except re.error as e:
            return json.dumps({"error": f"Invalid regular expression: {e}"})
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def read_source_file(file_path: str, start_line: int = None, num_lines: int = None) -> str:
        """Read specific source file from AzerothCore."""
        if not AZEROTHCORE_SRC_PATH.exists():
            return json.dumps({"error": "AzerothCore source path not configured"})

        try:
            full_path = path_inside(AZEROTHCORE_SRC_PATH, file_path)
            if full_path is None:
                return json.dumps({"error": "Path traversal not allowed"})
            if not full_path.exists():
                return json.dumps({"error": f"File not found: {file_path}"})

            with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                if start_line is not None or num_lines:
                    start_line = max(1, start_line or 1)
                    all_lines = f.readlines()
                    if num_lines:
                        lines = all_lines[start_line-1:start_line-1+num_lines]
                    else:
                        lines = all_lines[start_line-1:]
                    content = ''.join(lines)
                else:
                    content = f.read()

            return json.dumps({"file": file_path, "content": content})
        except Exception as e:
            return json.dumps({"error": str(e)})
