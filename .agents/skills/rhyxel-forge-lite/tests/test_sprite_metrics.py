import sys
import tempfile
import unittest
from pathlib import Path
from subprocess import run

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sprite_metrics


class SpriteMetricsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "hero.png"
        Image.new("RGBA", (16, 12), "white").save(self.path)

    def test_valid_grid(self):
        metrics = sprite_metrics.measure_sheet(self.path, 4, 2)
        self.assertEqual(metrics["cell"], [4, 6])
        self.assertEqual(metrics["refH"], 6)
        self.assertEqual(metrics["bottoms"], [6, 6])

    def test_invalid_grid_or_reference(self):
        for args in [(0,4,0),(4,-1,0),(5,4,0),(4,5,0),(4,4,-1),(4,4,4)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                sprite_metrics.measure_sheet(self.path, *args)

    def test_transparent_sheet(self):
        Image.new("RGBA", (16, 12)).save(self.path)
        with self.assertRaisesRegex(ValueError, "transparent"):
            sprite_metrics.measure_sheet(self.path)

    def test_cli_invalid_grid(self):
        result = run([sys.executable, sprite_metrics.__file__, str(self.path),
                      "--cols", "0", "--json"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("positive", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.stdout, "")
