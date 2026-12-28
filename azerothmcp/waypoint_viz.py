#!/usr/bin/env python3
"""Pictures of waypoint paths on the terrain"""

import json
from pathlib import Path

import numpy as np

from .config import MAPS_PATH
from .map_parser import MapParser
from .output_files import output_path, save_html

MARGIN = 30.0  # yards around the path
GRID_POINTS = 80


def _terrain(map_id: int, waypoints: list[dict]):
    """Ground heights around the path, or None where the map files have no tile."""
    xs = [w["position_x"] for w in waypoints]
    ys = [w["position_y"] for w in waypoints]
    x_axis = np.linspace(min(xs) - MARGIN, max(xs) + MARGIN, GRID_POINTS)
    y_axis = np.linspace(min(ys) - MARGIN, max(ys) + MARGIN, GRID_POINTS)
    parser = MapParser(str(MAPS_PATH))
    heights = [[parser.get_height_at(map_id, x, y) for y in y_axis] for x in x_axis]
    has_terrain = any(h is not None for row in heights for h in row)
    return x_axis, y_axis, heights, has_terrain


def draw_path_2d(path_id: int, map_id: int, waypoints: list[dict]) -> tuple[Path, bool]:
    # Not pyplot: it keeps global state, and tools run in parallel threads
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    x_axis, y_axis, heights, has_terrain = _terrain(map_id, waypoints)
    figure = Figure(figsize=(10, 10))
    FigureCanvasAgg(figure)
    axes = figure.add_subplot()
    if has_terrain:
        ground = axes.contourf(y_axis, x_axis, np.array(heights, dtype=float), levels=30, cmap="terrain")
        figure.colorbar(ground, label="Height")

    axes.plot([w["position_y"] for w in waypoints], [w["position_x"] for w in waypoints], "r.-")
    for w in waypoints:
        axes.annotate(str(w["point"]), (w["position_y"], w["position_x"]))
    axes.set(title=f"Path {path_id}, map {map_id}", xlabel="Y (west is left)", ylabel="X (north is up)")
    axes.set_aspect("equal")
    axes.invert_xaxis()

    path = output_path(f"waypoints_{path_id}.png")
    figure.savefig(path, dpi=120)
    return path, has_terrain


def draw_path_3d(path_id: int, map_id: int, waypoints: list[dict]) -> tuple[Path, bool]:
    x_axis, y_axis, heights, has_terrain = _terrain(map_id, waypoints)
    traces = [{
        "type": "scatter3d", "mode": "lines+markers+text", "name": "Waypoints",
        "x": [w["position_y"] for w in waypoints],
        "y": [w["position_x"] for w in waypoints],
        "z": [w["position_z"] for w in waypoints],
        "text": [str(w["point"]) for w in waypoints],
        "line": {"color": "red", "width": 5}, "marker": {"color": "red", "size": 4},
    }]
    if has_terrain:
        traces.append({
            "type": "surface", "name": "Terrain", "colorscale": "Earth", "opacity": 0.8,
            "x": y_axis.tolist(), "y": x_axis.tolist(), "z": heights,
        })
    layout = {
        "title": {"text": f"Path {path_id}, map {map_id}"},
        "scene": {
            "aspectmode": "data",
            "xaxis": {"title": {"text": "Y"}, "autorange": "reversed"},
            "yaxis": {"title": {"text": "X"}},
            "zaxis": {"title": {"text": "Z"}},
        },
    }
    html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Path {path_id}</title>
<script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script></head>
<body><div id="viz" style="height:95vh"></div>
<script>Plotly.newPlot("viz", {json.dumps(traces)}, {json.dumps(layout)});</script></body>
</html>"""
    return save_html(f"waypoints_{path_id}.html", html), has_terrain
