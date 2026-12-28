#!/usr/bin/env python3
#
# This file is part of the AzerothCore Project. See AUTHORS file for Copyright information
#
# This program is free software; you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation; either version 2 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with
# this program. If not, see <http://www.gnu.org/licenses/>.
#
"""
MCP Tools for AzerothCore

Every category is a module with a register function. The settings decide which ones are loaded.
"""

import logging
from importlib import import_module
from types import SimpleNamespace

from ..config import (
    ENABLE_DBC_PARSER, ENABLE_GHOST_ACTOR, ENABLE_PACKET_PARSER, ENABLE_SANDBOX, ENABLE_SOURCE_CODE,
    ENABLE_TOOL_LIST, ENABLE_WIKI, LOG_LEVEL, LOG_TOOL_CALLS, SOAP_ENABLED,
)

# Configure logging based on settings
if LOG_TOOL_CALLS:
    from ..logging import tool_logger
    tool_logger.logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))

# Category, description, module and register function, enabled
CATEGORIES = [
    ("database", "SQL queries and schema inspection", "database.register_database_tools", True),
    ("creatures", "NPC/creature data and search", "creatures.register_creature_tools", True),
    ("smartai", "SmartAI scripting system", "smartai.register_smartai_tools", True),
    ("gameobjects", "GameObject data and search", "gameobjects.register_gameobject_tools", True),
    ("quests", "Quest data and diagnostics", "quests.register_quest_tools", True),
    ("items", "Item data and search", "items.register_item_tools", True),
    ("spells", "Spell data, procs, names and search", "spells.register_spell_tools", True),
    ("procs", "Spell proc system (spell_proc table, QAston system)", "procs.register_proc_tools", True),
    ("dbc", "All DBC files with the rows of the *_dbc tables", "dbc_tables.register_dbc_table_tools", ENABLE_DBC_PARSER),
    ("conditions", "Database conditions for loot, gossip, quests, etc.", "conditions.register_condition_tools", True),
    ("waypoints", "Waypoint paths and visualization", "waypoints.register_waypoint_tools", True),
    ("soap", "Live server GM commands via SOAP", "soap.register_soap_tools", SOAP_ENABLED),
    ("ghostactor", "Ghost Actor System 3D visualization (demo + real data)", "ghostactor.register_ghostactor_tools",
     ENABLE_GHOST_ACTOR),
    ("wiki", "AzerothCore wiki documentation", "wiki.register_wiki_tools", ENABLE_WIKI),
    ("source", "C++ source code search and reading", "source.register_source_tools", ENABLE_SOURCE_CODE),
    ("sandbox", "Programmatic multi-query investigations (execute Python code)", "sandbox.register_sandbox_tools",
     ENABLE_SANDBOX),
    ("packets", "WowPacketParser sniff analysis (targeted extraction)", "packets.register_packet_tools",
     ENABLE_PACKET_PARSER),
]


def register_all_tools(mcp):
    """Register all enabled tools with the MCP server."""
    catalog = {}

    def tool():
        def register(function):
            catalog[category]["tools"].append(function.__name__)
            # The answers are JSON text already, structured output would send each one twice
            return mcp.tool(structured_output=False)(function)
        return register

    recorder = SimpleNamespace(tool=tool)
    for category, description, path, enabled in CATEGORIES:
        if enabled:
            catalog[category] = {"description": description, "tools": []}
            module, function = path.split(".")
            getattr(import_module(f".{module}", __name__), function)(recorder)

    if ENABLE_TOOL_LIST:
        from .discovery import register_discovery_tools
        register_discovery_tools(mcp, catalog)
