#!/usr/bin/env python3
"""Paths that come from a tool call"""

from pathlib import Path


def path_inside(root: Path, relative: str) -> Path | None:
    """The path below root, or None if it leads out of that folder."""
    root = root.resolve()
    path = (root / relative).resolve()
    return path if path.is_relative_to(root) else None
