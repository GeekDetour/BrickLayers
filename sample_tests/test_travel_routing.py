import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bricklayers import BrickLayersProcessor, GCodeFeature, GCodeLine, ObjectEntry


class TravelRoutingTests(unittest.TestCase):
    def setUp(self):
        self.processor = BrickLayersProcessor()
        self.processor.travel_graph = {
            (0.0, 0.0): {(2.0, 0.0): 2.0},
            (2.0, 0.0): {(0.0, 0.0): 2.0, (2.0, 2.0): 2.0},
            (2.0, 2.0): {(2.0, 0.0): 2.0, (4.0, 2.0): 2.0},
            (4.0, 2.0): {(2.0, 2.0): 2.0},
        }
        self.processor._index_travel_graph()

    def test_routes_from_and_to_nearby_edge_projections(self):
        start = SimpleNamespace(x=1.0, y=0.3)
        target = SimpleNamespace(x=3.0, y=2.3)

        route = self.processor.find_travel_route(start, target)

        self.assertIsNotNone(route)
        self.assertEqual(route[0], (1.0, 0.3))
        self.assertEqual(route[-1], (3.0, 2.3))
        self.assertTrue(any(point[1] == 0.0 for point in route))
        self.assertTrue(any(point[1] == 2.0 for point in route))

    def test_cached_route_is_reversible(self):
        start = SimpleNamespace(x=1.0, y=0.3)
        target = SimpleNamespace(x=3.0, y=2.3)

        forward = self.processor.find_travel_route(start, target)
        backward = self.processor.find_travel_route(target, start)

        self.assertEqual(backward, list(reversed(forward)))

    def test_cached_travel_moves_emit_waypoints(self):
        start = SimpleNamespace(x=1.0, y=0.3)
        target = SimpleNamespace(x=3.0, y=2.3)
        simulator = SimpleNamespace(travel_speed=3000)

        moves = self.processor._cached_travel_moves(start, target, simulator)

        self.assertGreater(len(moves), 1)
        self.assertTrue(all("BRICK: Orca Travel Waypoint" in move.gcode for move in moves))

    def test_travel_speed_is_converted_once_for_waypoint_route(self):
        class CountingSpeed:
            conversions = 0

            def __int__(self):
                self.conversions += 1
                return 3000

        self.processor.travel_threshold = 0
        speed = CountingSpeed()
        simulator = SimpleNamespace(
            travel_speed=speed,
            retraction_length=0,
            retraction_speed=0,
            wipe_speed=0,
        )
        moves = self.processor.travel_to(
            SimpleNamespace(x=3.0, y=2.3, f=3000),
            simulator,
            SimpleNamespace(),
            start_state=SimpleNamespace(x=1.0, y=0.3),
        )

        self.assertEqual(speed.conversions, 1)
        self.assertTrue(any("F3000" in move.gcode for move in moves))

    def test_waypoint_route_is_anchored_before_wipe_and_retraced(self):
        self.processor.travel_graph = {
            (0.0, 0.0): {(5.0, 5.0): 7.07},
            (5.0, 5.0): {(0.0, 0.0): 7.07, (10.0, 0.0): 7.07},
            (10.0, 0.0): {(5.0, 5.0): 7.07},
        }
        self.processor._index_travel_graph()
        loop = [GCodeLine(
            "G1 X0 Y0 E1\n",
            previous=SimpleNamespace(x=-4.0, y=0.0, z=1.0),
            current=SimpleNamespace(x=0.0, y=0.0, z=1.0, is_extruding=True),
        )]
        feature = SimpleNamespace(
            const_wipe_start="; WIPE_START\n",
            const_wipe_end="; WIPE_END\n",
        )
        simulator = SimpleNamespace(
            travel_speed=30000,
            retraction_length=1.0,
            retraction_speed=1800,
            wipe_speed=3000,
            retracted=0.0,
        )

        moves = self.processor.travel_to(
            SimpleNamespace(x=10.0, y=0.0, z=1.0, f=1200),
            simulator,
            feature,
            loop=loop,
            z=1.0,
        )
        commands = [move.gcode for move in moves]
        wipe_end = next(i for i, line in enumerate(commands) if "WIPE_END" in line)
        return_to_loop = next(i for i, line in enumerate(commands) if "Return from wipe" in line)
        cached_route = next(i for i, line in enumerate(commands) if "Orca Travel Waypoint" in line)

        self.assertIn("G1 X0.00 Y0.00", commands[return_to_loop])
        self.assertLess(wipe_end, return_to_loop)
        self.assertLess(return_to_loop, cached_route)

    def test_disconnected_waypoint_network_returns_no_route(self):
        self.processor.travel_graph = {
            (0.0, 0.0): {(1.0, 0.0): 1.0},
            (1.0, 0.0): {(0.0, 0.0): 1.0},
            (10.0, 0.0): {(11.0, 0.0): 1.0},
            (11.0, 0.0): {(10.0, 0.0): 1.0},
        }
        self.processor._index_travel_graph()

        route = self.processor.find_travel_route(
            SimpleNamespace(x=0.5, y=0.2),
            SimpleNamespace(x=10.5, y=0.2),
        )

        self.assertIsNone(route)

    def test_waypoint_collection_excludes_startup_and_post_print_travels(self):
        gcode = [
            "M83\n",
            "; CHANGE_LAYER\n",
            "G1 Z0.2 F3000\n",
            "G1 X1 Y0 E1\n",
            "G1 X2 Y0 F3000\n",
            "; CHANGE_LAYER\n",
            "G1 Z0.4\n",
            "G1 X3 Y0 E1\n",
            "G1 X4 Y0 F3000\n",
            "; CHANGE_LAYER\n",
            "G1 Z0.6\n",
            "G1 X5 Y0 E1\n",
            "G1 X6 Y0 F3000\n",
            "; CHANGE_LAYER\n",
            "G1 Z0.8\n",
            "G1 X7 Y0 F3000\n",
            "; WIPE_START\n",
            "G1 X7.5 Y0 E-0.1 F3000\n",
            "; WIPE_END\n",
            "G1 X7.75 Y0 F3000 ; BRICK: Orca Travel Waypoint\n",
            "G1 X8 Y0 E1\n",
            "G1 X9 Y0 F3000\n",
        ]
        processor = BrickLayersProcessor()

        processor.collect_surface_envelopes(gcode)

        self.assertIn((7.0, 0.0), processor.travel_graph.get((6.0, 0.0), {}))
        self.assertNotIn((2.0, 0.0), processor.travel_graph.get((1.0, 0.0), {}))
        self.assertNotIn((4.0, 0.0), processor.travel_graph.get((3.0, 0.0), {}))
        self.assertNotIn((6.0, 0.0), processor.travel_graph.get((5.0, 0.0), {}))
        self.assertIn((7.5, 0.0), processor.travel_graph.get((7.0, 0.0), {}))
        self.assertNotIn((7.75, 0.0), processor.travel_graph.get((7.5, 0.0), {}))
        self.assertNotIn((9.0, 0.0), processor.travel_graph.get((8.0, 0.0), {}))

    def test_waypoint_graphs_are_scoped_to_object_and_drop_handoff_travel(self):
        gcode = [
            "; print_sequence = by object\n",
            "; printing object PartA id:0 copy 0\n",
            "; start printing object, unique label id: 2722\n",
            "; CHANGE_LAYER\n", "G1 Z0.2\n", "G1 X1 Y0 E1\n",
            "; CHANGE_LAYER\n", "G1 Z0.4\n", "G1 X2 Y0 E2\n",
            "; CHANGE_LAYER\n", "G1 Z0.6\n", "G1 X3 Y0 E3\n",
            "; CHANGE_LAYER\n", "G1 Z0.8\n", "G1 X4 Y0 E4\n", "G1 X5 Y0 F3000\n",
            "; stop printing object PartA id:0 copy 0\n",
            "G1 X50 Y50 F30000\n",
            "; printing object PartB id:1 copy 0\n",
            "; start printing object, unique label id: 2923\n",
            "; CHANGE_LAYER\n", "G1 Z1.0\n", "G1 X101 Y0 E5\n",
            "; CHANGE_LAYER\n", "G1 Z1.2\n", "G1 X102 Y0 E6\n",
            "; CHANGE_LAYER\n", "G1 Z1.4\n", "G1 X103 Y0 E7\n",
            "; CHANGE_LAYER\n", "G1 Z1.6\n", "G1 X104 Y0 E8\n", "G1 X105 Y0 F3000\n", "G1 X106 Y0 E9\n",
        ]
        processor = BrickLayersProcessor()

        processor.collect_surface_envelopes(gcode)

        object_a = ObjectEntry.entry_from_name("PartA id:0 copy 0")
        object_b = ObjectEntry.entry_from_name("PartB id:1 copy 0")
        self.assertEqual(processor.print_sequence, "by object")
        self.assertIn((5.0, 0.0), processor.object_travel_routers[object_a.name].travel_graph[(4.0, 0.0)])
        self.assertNotIn((50.0, 50.0), processor.travel_graph.get((5.0, 0.0), {}))
        self.assertNotIn((50.0, 50.0), processor.object_travel_routers[object_a.name].travel_graph.get((5.0, 0.0), {}))
        object_b_graph = processor.object_travel_routers[object_b.name].travel_graph
        self.assertIn((105.0, 0.0), object_b_graph[(104.0, 0.0)])
        self.assertNotIn((102.0, 0.0), object_b_graph.get((101.0, 0.0), {}))
        self.assertIsNone(processor.find_travel_route(
            SimpleNamespace(x=4.5, y=0.0),
            SimpleNamespace(x=101.5, y=0.0),
            object_a.name,
        ))

    def test_paired_object_markers_preserve_instance_identity(self):
        feature = GCodeFeature()

        feature.parse_gcode_line("; printing object Part id:0 copy 0\n")
        instance = feature.current_object
        feature.parse_gcode_line("; start printing object, unique label id: 2722\n")

        self.assertIs(feature.current_object, instance)
        self.assertEqual(feature.current_object.name, "Part id:0 copy 0")

    def test_by_layer_object_transition_wipes_three_mm_then_lifts_and_retracts(self):
        source = ObjectEntry.entry_from_name("TransitionSource")
        target = ObjectEntry.entry_from_name("TransitionTarget")
        line = GCodeLine(
            "G1 X4 Y0 E1\n",
            previous=SimpleNamespace(x=0.0, y=0.0, z=1.0),
            current=SimpleNamespace(x=4.0, y=0.0, z=1.0, is_extruding=True),
            object_ref=source,
        )
        feature = SimpleNamespace(
            current_object=target,
            const_wipe_start="; WIPE_START\n",
            const_wipe_end="; WIPE_END\n",
        )
        simulator = SimpleNamespace(
            retraction_length=0.8,
            retraction_speed=1800,
            wipe_speed=3000,
            travel_speed=30000,
            retracted=0.0,
        )
        processor = BrickLayersProcessor()

        moves = processor.travel_to(
            SimpleNamespace(x=20.0, y=0.0, z=1.0, f=1200),
            simulator,
            feature,
            loop=[line],
            object_name=target.name,
        )
        commands = [move.gcode for move in moves]

        self.assertTrue(any("G1 X1.000 Y0.000 ; BRICK: Wipe" in line for line in commands))
        self.assertLess(next(i for i, line in enumerate(commands) if "WIPE_END" in line),
                        next(i for i, line in enumerate(commands) if "Object transition Z-Hop" in line))
        self.assertLess(next(i for i, line in enumerate(commands) if "Object transition Z-Hop" in line),
                        next(i for i, line in enumerate(commands) if "Object transition retraction" in line))
        self.assertLess(next(i for i, line in enumerate(commands) if "Object transition retraction" in line),
                        next(i for i, line in enumerate(commands) if "Object transition travel" in line))
        self.assertLess(next(i for i, line in enumerate(commands) if "Object transition Z-Down" in line),
                        next(i for i, line in enumerate(commands) if "Object transition unretract" in line))


if __name__ == "__main__":
    unittest.main()