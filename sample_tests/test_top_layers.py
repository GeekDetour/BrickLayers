import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bricklayers import BrickLayersProcessor


class TopLayerIgnoreTests(unittest.TestCase):
    def test_preserves_configured_number_of_final_layers(self):
        gcode = [
            "M83\n",
            "; CHANGE_LAYER\n", ";Z:0.2\n", ";HEIGHT:0.2\n",
            ";TYPE:Inner wall\n", "G1 X0 Y0 F3000\n", "G1 X10 Y0 E1 F1000\n",
            ";TYPE:Outer wall\n", "G1 X20 Y0 E2\n",
            "; CHANGE_LAYER\n", ";Z:0.4\n", ";HEIGHT:0.2\n",
            ";TYPE:Inner wall\n", "G1 X20 Y0 F3000\n", "G1 X30 Y0 E3 F1000\n",
            ";TYPE:Outer wall\n", "G1 X40 Y0 E4\n",
        ]
        processor = BrickLayersProcessor(
            extrusion_global_multiplier=1.1,
            start_at_layer=1,
            top_layers_to_ignore=1,
        )
        processor.collect_surface_envelopes(gcode)

        output = "".join(processor.process_gcode(gcode))

        self.assertIn("G1 X10 Y0 E1.10000 F1000\n", output)
        self.assertIn("G1 X30 Y0 E3 F1000\n", output)
        self.assertNotIn("G1 X30 Y0 E3.30000 F1000\n", output)

    def test_top_layer_exclusion_requires_layer_count_prepass(self):
        processor = BrickLayersProcessor(top_layers_to_ignore=1)

        with self.assertRaisesRegex(RuntimeError, "collect_surface_envelopes"):
            list(processor.process_gcode([]))

    def test_top_layer_count_is_applied_per_object_instance(self):
        gcode = [
            "; printing object PartA id:0 copy 0\n",
            "; start printing object, unique label id: 2722\n",
            "; CHANGE_LAYER\n", "G1 X1 Y0 E1\n",
            "; CHANGE_LAYER\n", "G1 X2 Y0 E2\n",
            "; stop printing object PartA id:0 copy 0\n",
            "; printing object PartB id:1 copy 0\n",
            "; start printing object, unique label id: 2923\n",
            "; CHANGE_LAYER\n", "G1 X3 Y0 E3\n",
            "; CHANGE_LAYER\n", "G1 X4 Y0 E4\n",
            "; CHANGE_LAYER\n", "G1 X5 Y0 E5\n",
        ]
        processor = BrickLayersProcessor(start_at_layer=0, top_layers_to_ignore=1)
        processor.collect_surface_envelopes(gcode)

        self.assertTrue(processor.should_process_layer(1, object_name="PartA id:0 copy 0"))
        self.assertFalse(processor.should_process_layer(2, object_name="PartA id:0 copy 0"))
        self.assertTrue(processor.should_process_layer(4, object_name="PartB id:1 copy 0"))
        self.assertFalse(processor.should_process_layer(5, object_name="PartB id:1 copy 0"))

    def test_rejects_negative_top_layer_count(self):
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            BrickLayersProcessor(top_layers_to_ignore=-1)


if __name__ == "__main__":
    unittest.main()
