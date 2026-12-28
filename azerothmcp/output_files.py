#!/usr/bin/env python3
"""Files that tools write for the user to open"""

import tempfile
from pathlib import Path


def output_path(filename: str) -> Path:
    """Path in the system's temp folder, which differs per operating system."""
    return Path(tempfile.gettempdir()) / filename


def save_html(filename: str, html: str) -> Path:
    path = output_path(filename)
    path.write_text(html, encoding="utf-8")
    return path
