#!/usr/bin/env python3
"""Focused tests for existing-vias-only routing helpers.

    python3 tests/test_existing_vias_only.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rust_router"))

from grid_router import GridObstacleMap
from kicad_parser import BoardInfo, Net, Pad, PCBData, Segment, Via
from obstacle_map import (
    add_same_net_via_clearance,
    build_obstacle_map,
    get_assignable_layer_transition_vias,
    get_same_net_layer_transition_positions,
)
from pcb_modification import add_route_to_pcb_data
from routing_config import GridCoord, GridRouteConfig
from single_ended_routing import _path_to_segments_vias


def _pad(x, y, net_id=5, drill=0.3):
    return Pad(
        component_ref="J1", pad_number="1", global_x=x, global_y=y,
        local_x=0.0, local_y=0.0, size_x=0.6, size_y=0.6,
        shape="circle", layers=["*.Cu"], net_id=net_id, net_name="NET",
        drill=drill,
    )


def _pcb(vias=None, pads=None):
    pads = pads or []
    net = Net(5, "NET", pads=list(pads))
    return PCBData(
        board_info=BoardInfo({0: "F.Cu", 31: "B.Cu"}, ["F.Cu", "B.Cu"]),
        nets={5: net},
        footprints={},
        vias=list(vias or []),
        segments=[],
        pads_by_net={5: list(pads)},
    )


def run():
    fails = []

    def check(name, cond):
        if not cond:
            fails.append(name)

    config = GridRouteConfig(grid_step=0.1, via_size=0.5, via_drill=0.3, clearance=0.25)
    existing_only_config = GridRouteConfig(
        grid_step=0.1, via_size=0.5, via_drill=0.3, clearance=0.25,
        existing_vias_only=True,
    )
    coord = GridCoord(config.grid_step)
    same_net_via = Via(1.0, 1.0, 0.5, 0.3, ["F.Cu", "B.Cu"], 5)
    other_net_via = Via(2.0, 2.0, 0.5, 0.3, ["F.Cu", "B.Cu"], 6)
    netless_via = Via(4.0, 4.0, 0.5, 0.3, ["F.Cu", "B.Cu"], 0)
    th_pad = _pad(3.0, 3.0)
    pcb = _pcb(vias=[same_net_via, other_net_via, netless_via], pads=[th_pad])

    transitions = get_same_net_layer_transition_positions(pcb, 5, config)
    check("includes same-net via", coord.to_grid(1.0, 1.0) in transitions)
    check("excludes other-net via", coord.to_grid(2.0, 2.0) not in transitions)
    check("excludes netless via when existing-only is off", coord.to_grid(4.0, 4.0) not in transitions)
    check("includes through-hole pad", coord.to_grid(3.0, 3.0) in transitions)

    existing_only_transitions = get_same_net_layer_transition_positions(pcb, 5, existing_only_config)
    check("existing-only includes netless via", coord.to_grid(4.0, 4.0) in existing_only_transitions)
    assignable = get_assignable_layer_transition_vias(pcb, 5, existing_only_config)
    check("netless via is assignable", assignable.get(coord.to_grid(4.0, 4.0)) is netless_via)

    obstacles = GridObstacleMap(2)
    add_same_net_via_clearance(obstacles, pcb, 5, config)
    vx, vy = coord.to_grid(1.0, 1.0)
    check("same-net via center stays unblocked", not obstacles.is_via_blocked(vx, vy))

    legacy_obstacles = build_obstacle_map(pcb, config, 5)
    check("legacy obstacle map marks existing via free", legacy_obstacles.is_free_via(vx, vy))
    existing_only_obstacles = build_obstacle_map(pcb, existing_only_config, 5)
    nx, ny = coord.to_grid(4.0, 4.0)
    check("existing-only marks netless via free", existing_only_obstacles.is_free_via(nx, ny))
    check("existing-only leaves netless via center unblocked", not existing_only_obstacles.is_via_blocked(nx, ny))

    path = [(0, 0, 0), (10, 0, 0), (10, 0, 1), (20, 0, 1)]
    _segments, vias = _path_to_segments_vias(
        path, coord, ["F.Cu", "B.Cu"], 5, config,
        start_original=None, end_original=None,
        through_hole_positions={coord.to_grid(1.0, 0.0)},
    )
    check("layer change at existing transition emits no via", len(vias) == 0)

    routed = {
        'new_segments': [Segment(0.0, 0.0, 1.0, 0.0, 0.2, "F.Cu", 5)],
        'new_vias': [],
        'assigned_existing_vias': [{'x': 4.0, 'y': 4.0, 'old_net_id': 0, 'net_id': 5}],
    }
    add_route_to_pcb_data(pcb, routed)
    check("used netless via is assigned to routed net", netless_via.net_id == 5)

    if fails:
        print("FAIL:")
        for name in fails:
            print(f"  - {name}")
        return False
    print("PASS: existing-vias-only helpers")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
