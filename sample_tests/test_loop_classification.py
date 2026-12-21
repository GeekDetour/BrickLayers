import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bricklayers import BrickLayersProcessor, ObjectEntry


def make_loop(bounds, object_ref=None):
    min_x, min_y, max_x, max_y = bounds
    return [
        SimpleNamespace(
            current=SimpleNamespace(x=x, y=y, is_extruding=True),
            object=object_ref,
            looporder=None,
            concentric_group=None,
        )
        for x, y in (
            (min_x, min_y),
            (max_x, min_y),
            (max_x, max_y),
            (min_x, max_y),
        )
    ]


class LoopClassificationTests(unittest.TestCase):
    def classify(self, bounds):
        loops = [make_loop(box) for box in bounds]
        return loops, BrickLayersProcessor.calculate_loop_depth(loops)

    def test_nested_walls_alternate_with_outer_wall_at_nominal_height(self):
        loops, moving = self.classify([
            (0, 0, 10, 10),
            (1, 1, 9, 9),
            (2, 2, 8, 8),
        ])

        self.assertEqual(moving, [False, True, False])
        self.assertEqual([loop[0].looporder for loop in loops], [0, 1, 2])

    def test_nested_wall_depth_does_not_depend_on_print_order(self):
        _, moving = self.classify([
            (3, 3, 7, 7),
            (2, 2, 8, 8),
            (1, 1, 9, 9),
            (0, 0, 10, 10),
        ])

        self.assertEqual(moving, [True, False, True, False])

    def test_independent_orphan_loop_moves_with_nested_walls(self):
        _, moving = self.classify([
            (1, 1, 9, 9),
            (12, 0, 14, 2),
            (0, 0, 10, 10),
            (2, 2, 8, 8),
        ])

        self.assertEqual(moving, [True, True, False, False])

    def test_nested_sibling_loops_share_depth(self):
        _, moving = self.classify([
            (0, 0, 10, 10),
            (1, 1, 4, 4),
            (6, 6, 9, 9),
        ])

        self.assertEqual(moving, [False, True, True])

    def test_overlapping_objects_are_classified_independently(self):
        object_a = ObjectEntry.entry_from_name("LoopTestObjectA")
        object_b = ObjectEntry.entry_from_name("LoopTestObjectB")
        loops = [
            make_loop((0, 0, 10, 10), object_a),
            make_loop((1, 1, 9, 9), object_b),
        ]

        self.assertEqual(BrickLayersProcessor.calculate_loop_depth(loops), [True, True])

        loops[1] = make_loop((1, 1, 9, 9), object_a)
        self.assertEqual(BrickLayersProcessor.calculate_loop_depth(loops), [False, True])

    def test_identical_bounds_form_a_stable_ordered_chain(self):
        _, moving = self.classify([(0, 0, 10, 10)] * 3)

        self.assertEqual(moving, [False, True, False])


if __name__ == "__main__":
    unittest.main()
