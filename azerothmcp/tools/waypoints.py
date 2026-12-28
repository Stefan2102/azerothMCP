#!/usr/bin/env python3
"""Waypoint tools"""

import json
from typing import Optional

from ..db import execute_query
from ..config import ENABLE_VISUALIZATION


def register_waypoint_tools(mcp):
    """Register waypoint-related tools."""

    @mcp.tool()
    def get_waypoint_path(path_id: int, full: bool = False) -> str:
        """Get waypoint path data (compacted by default, use full=True for all fields)."""
        try:
            waypoints = execute_query(
                "SELECT * FROM waypoint_data WHERE id = %s ORDER BY point",
                "world",
                (path_id,)
            )
            if not waypoints:
                return json.dumps({"error": f"No waypoints found for path_id {path_id}"})

            if full:
                return json.dumps(waypoints, default=str)

            # Compact waypoints 
            compact_waypoints = []
            for wp in waypoints:
                compact = {
                    "point": wp["point"],
                    "x": wp["position_x"],
                    "y": wp["position_y"],
                    "z": wp["position_z"],
                }

                # Add optional fields only if non-default
                if wp.get("orientation") is not None:
                    compact["orientation"] = wp["orientation"]
                if wp.get("delay"):
                    compact["delay"] = wp["delay"]
                if wp.get("move_type"):
                    compact["move_type"] = wp["move_type"]
                if wp.get("action"):
                    compact["action"] = wp["action"]
                if wp.get("action_chance") and wp["action_chance"] != 100:
                    compact["action_chance"] = wp["action_chance"]

                compact_waypoints.append(compact)

            return json.dumps({
                "path_id": path_id,
                "waypoint_count": len(compact_waypoints),
                "waypoints": compact_waypoints,
                "_hint": "Use full=True for all fields"
            }, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def get_creature_waypoints(creature_entry: int, full: bool = False) -> str:
        """Get all waypoint paths for a creature (compacted by default, use full=True for all fields)."""
        try:
            creature_addons = execute_query(
                "SELECT guid, path_id FROM creature_addon WHERE path_id != 0 AND guid IN (SELECT guid FROM creature WHERE id = %s)",
                "world",
                (creature_entry,)
            )

            if not creature_addons:
                return json.dumps({"message": f"No waypoint paths found for creature {creature_entry}"})

            paths = []
            for addon in creature_addons:
                waypoints = execute_query(
                    "SELECT * FROM waypoint_data WHERE id = %s ORDER BY point",
                    "world",
                    (addon["path_id"],)
                )
                if waypoints:
                    if full:
                        paths.append({
                            "guid": addon["guid"],
                            "path_id": addon["path_id"],
                            "waypoints": waypoints
                        })
                    else:
                        # Compact waypoints
                        compact_waypoints = []
                        for wp in waypoints:
                            compact = {
                                "point": wp["point"],
                                "x": wp["position_x"],
                                "y": wp["position_y"],
                                "z": wp["position_z"],
                            }
                            if wp.get("orientation") is not None:
                                compact["orientation"] = wp["orientation"]
                            if wp.get("delay"):
                                compact["delay"] = wp["delay"]
                            if wp.get("move_type"):
                                compact["move_type"] = wp["move_type"]
                            if wp.get("action"):
                                compact["action"] = wp["action"]
                            if wp.get("action_chance") and wp["action_chance"] != 100:
                                compact["action_chance"] = wp["action_chance"]
                            compact_waypoints.append(compact)

                        paths.append({
                            "guid": addon["guid"],
                            "path_id": addon["path_id"],
                            "waypoint_count": len(compact_waypoints),
                            "waypoints": compact_waypoints
                        })

            return json.dumps({
                "creature_entry": creature_entry,
                "path_count": len(paths),
                "paths": paths,
                "_hint": "Use full=True for all waypoint fields"
            }, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_waypoint_paths(path_id_pattern: Optional[int] = None, limit: int = 50) -> str:
        """Find waypoint paths in the database. The pattern matches any part of the path ID."""
        try:
            if path_id_pattern:
                waypoints = execute_query(
                    f"SELECT DISTINCT id FROM waypoint_data WHERE id LIKE %s ORDER BY id LIMIT {min(limit, 100)}",
                    "world",
                    (f"%{path_id_pattern}%",)
                )
            else:
                waypoints = execute_query(
                    f"SELECT DISTINCT id FROM waypoint_data ORDER BY id LIMIT {min(limit, 100)}",
                    "world"
                )
            
            return json.dumps([{"path_id": w["id"]} for w in waypoints])
        except Exception as e:
            return json.dumps({"error": str(e)})

    if ENABLE_VISUALIZATION:
        from ..waypoint_viz import draw_path_2d, draw_path_3d

        def draw(path_id: int, map_id: int, draw_path) -> str:
            try:
                waypoints = execute_query(
                    "SELECT * FROM waypoint_data WHERE id = %s ORDER BY point",
                    "world",
                    (path_id,)
                )
                if not waypoints:
                    return json.dumps({"error": f"No waypoints found for path_id {path_id}"})

                path, has_terrain = draw_path(path_id, map_id, waypoints)
                return json.dumps({
                    "file": str(path),
                    "open_in_browser": path.as_uri(),
                    "waypoint_count": len(waypoints),
                    "terrain": has_terrain
                })
            except Exception as e:
                return json.dumps({"error": str(e)})

        @mcp.tool()
        def visualize_waypoints(path_id: int, map_id: int) -> str:
            """Generate 2D PNG visualization on terrain."""
            return draw(path_id, map_id, draw_path_2d)

        @mcp.tool()
        def visualize_waypoints_3d(path_id: int, map_id: int) -> str:
            """Generate interactive 3D visualization (HTML file to open in a browser)."""
            return draw(path_id, map_id, draw_path_3d)
