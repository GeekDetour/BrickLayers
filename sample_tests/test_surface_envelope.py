import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bricklayers import BrickLayersProcessor


class SurfaceEnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.envelope = BrickLayersProcessor.prepare_surface_envelope([
            [0.0, 0.0, 10.0, 0.0, 10.0, 10.0, 0.0, 10.0, 0.0, 0.0]
        ])

    def test_contains_points_with_clearance(self):
        self.assertTrue(
            BrickLayersProcessor.point_inside_surface_envelope(5.0, 5.0, self.envelope, 0.2)
        )
        self.assertFalse(
            BrickLayersProcessor.point_inside_surface_envelope(0.1, 5.0, self.envelope, 0.2)
        )
        self.assertFalse(
            BrickLayersProcessor.point_inside_surface_envelope(5.0, 10.1, self.envelope, 0.2)
        )

    def test_clearance_checks_edges_across_y_bands(self):
        self.assertFalse(
            BrickLayersProcessor.point_inside_surface_envelope(0.1, 2.0, self.envelope, 0.2)
        )
        self.assertTrue(
            BrickLayersProcessor.point_inside_surface_envelope(5.0, 2.0, self.envelope, 0.2)
        )


if __name__ == "__main__":
    unittest.main()
