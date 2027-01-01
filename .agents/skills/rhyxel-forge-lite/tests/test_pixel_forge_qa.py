import json
import sys
import tempfile
import unittest
from pathlib import Path
from subprocess import run

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pixel_forge_qa as pfq


def _draw_figure(img, ox, oy, top_color, legs_offset=0, height=20):
    d = ImageDraw.Draw(img)
    # head + torso
    d.rectangle([ox + 4, oy, ox + 11, oy + 6], fill=top_color)
    d.rectangle([ox + 3, oy + 7, ox + 12, oy + height - 6], fill=(60, 90, 160, 255))
    # legs
    d.rectangle([ox + 3 - legs_offset, oy + height - 5, ox + 6 - legs_offset, oy + height], fill=(40, 40, 50, 255))
    d.rectangle([ox + 9 + legs_offset, oy + height - 5, ox + 12 + legs_offset, oy + height], fill=(40, 40, 50, 255))


class PixelForgeQATests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_duplicate_pose_detection(self):
        sheet = Image.new("RGBA", (96, 32), (0, 0, 0, 0))
        _draw_figure(sheet, 8, 6, (240, 200, 160, 255), legs_offset=0)
        # Col 1 shifted slightly right, identical pose
        _draw_figure(sheet, 42, 8, (240, 200, 160, 255), legs_offset=0)
        # Col 2 distinct stride pose
        _draw_figure(sheet, 72, 6, (240, 200, 160, 255), legs_offset=3)
        report = pfq.audit_sheet(np.array(sheet), cols=3, rows=1, dup_thresh=0.96)
        pairs = report["rows"][0]["duplicate_pairs"]
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["cols"], [0, 1])
        self.assertTrue(any("[DUPLICATE_POSE]" in w for w in report["warnings"]))

    def test_auto_align_locks_baseline(self):
        sheet = Image.new("RGBA", (96, 40), (0, 0, 0, 0))
        _draw_figure(sheet, 4, 2, (240, 200, 160, 255), legs_offset=0)
        _draw_figure(sheet, 42, 16, (240, 200, 160, 255), legs_offset=2)
        _draw_figure(sheet, 78, 8, (240, 200, 160, 255), legs_offset=3)
        raw = np.array(sheet)
        pre = pfq.audit_sheet(raw, cols=3, rows=1)
        self.assertTrue(any("[BASELINE_FLOAT]" in w for w in pre["warnings"]))

        aligned, count = pfq.auto_align_sheet(raw, cols=3, rows=1, baseline_y=36)
        self.assertEqual(count, 3)
        post = pfq.audit_sheet(aligned, cols=3, rows=1)
        self.assertFalse(any("[BASELINE_FLOAT]" in w for w in post["warnings"]))
        self.assertEqual(post["rows"][0]["median_baseline_y"], 36.0)

    def test_clean_orphans_removes_specks(self):
        img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        _draw_figure(img, 8, 6, (240, 200, 160, 255))
        arr = np.array(img)
        # Add 1px speck and 2px speck
        arr[0, 0] = [255, 0, 0, 255]
        arr[30, 30] = [0, 255, 0, 255]
        arr[30, 31] = [0, 255, 0, 255]
        cleaned, removed = pfq.remove_orphan_pixels(arr, max_component_size=2)
        self.assertEqual(removed, 3)
        self.assertEqual(int(cleaned[0, 0, 3]), 0)
        self.assertEqual(int(cleaned[30, 30, 3]), 0)
        self.assertEqual(int(cleaned[10, 14, 3]), 255)

    def test_master_palette_export_and_oklab_lock(self):
        ref = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        _draw_figure(ref, 8, 6, (240, 195, 160, 255))
        pal_path = self.dir / "master.hex"
        colors = pfq.save_palette(np.array(ref), pal_path, n_colors=4)
        self.assertGreaterEqual(len(colors), 2)

        new_sheet = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        # Slightly shifted colors & soft alpha edge
        _draw_figure(new_sheet, 8, 6, (238, 190, 152, 255), legs_offset=2)
        arr = np.array(new_sheet)
        arr[1, 1] = [240, 195, 160, 90]  # soft fringe below threshold
        pal_rgb = pfq.load_palette(pal_path)
        locked = pfq.map_to_palette_oklab(Image.fromarray(arr, mode="RGBA"), pal_rgb)
        locked_arr = np.array(locked)
        alpha = locked_arr[:, :, 3]
        self.assertEqual(int(((alpha > 0) & (alpha < 255)).sum()), 0)
        vis = locked_arr[alpha == 255, :3]
        allowed = {tuple(c.tolist()) for c in pal_rgb}
        actual = {tuple(c.tolist()) for c in vis}
        self.assertTrue(actual.issubset(allowed))

    def test_timing_presets_and_manifest(self):
        d_walk = pfq.build_frame_durations_ms(4, fps=8.0, preset="walk")
        d_atk = pfq.build_frame_durations_ms(4, fps=8.0, preset="attack")
        d_uni = pfq.build_frame_durations_ms(4, fps=8.0, preset="uniform")
        self.assertEqual(d_uni, [125, 125, 125, 125])
        self.assertNotEqual(d_walk[0], d_walk[1])
        self.assertGreater(d_atk[2], d_atk[1])

    def test_cli_pipeline_exports(self):
        in_path = self.dir / "raw.png"
        out_path = self.dir / "out.png"
        pal_path = self.dir / "pal.json"
        man_path = self.dir / "anim.json"
        sheet = Image.new("RGBA", (64, 32), (0, 0, 0, 0))
        _draw_figure(sheet, 4, 2, (240, 200, 160, 255), legs_offset=0)
        _draw_figure(sheet, 40, 9, (238, 196, 158, 255), legs_offset=2)
        sheet.save(in_path)

        res = run([
            sys.executable, str(Path(pfq.__file__)),
            "--input", str(in_path),
            "--cols", "2", "--rows", "1",
            "--fps", "8",
            "--clean-orphans", "--auto-align",
            "--quantize-colors", "4",
            "--export-palette", str(pal_path),
            "--export-manifest", str(man_path),
            "--timing-preset", "walk",
            "--output", str(out_path),
            "--json",
        ], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        report = json.loads(res.stdout)
        self.assertEqual(report["aligned_frames"], 2)
        self.assertEqual(report["soft_fringe_pixels"], 0)
        self.assertTrue(out_path.exists())
        self.assertTrue(pal_path.exists())
        self.assertTrue(man_path.exists())
        manifest = json.loads(man_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["timing_preset"], "walk")
        self.assertEqual(len(manifest["frames"]), 2)
        self.assertEqual(manifest["rows"][0]["pivot"][0], 16)

    def test_export_preview_gif_and_style_presets(self):
        gif_path = self.dir / "preview.gif"
        sheet = Image.new("RGBA", (64, 32), (0, 0, 0, 0))
        _draw_figure(sheet, 4, 4, (240, 200, 160, 255), legs_offset=0)
        _draw_figure(sheet, 40, 4, (240, 200, 160, 255), legs_offset=3)
        count = pfq.export_preview_gif(np.array(sheet), cols=2, rows=1, out_path=gif_path, row=0, fps=8.0, timing_preset="walk", scale=2)
        self.assertEqual(count, 2)
        with Image.open(gif_path) as g:
            self.assertEqual(g.format, "GIF")
            self.assertEqual(g.size, (64, 64))
            self.assertEqual(g.n_frames, 2)

        presets_path = Path(pfq.__file__).resolve().parents[1] / "templates" / "style_presets.json"
        data = json.loads(presets_path.read_text(encoding="utf-8"))
        self.assertEqual(set(data["presets"].keys()), {"hd2d_cinematic", "indie_action_sakuga", "cozy_modern_jrpg"})
        for p in data["presets"].values():
            self.assertEqual(len(p["logical_size"]), 2)
            self.assertIn(p["timing_preset"], {"uniform", "walk", "attack", "idle"})


if __name__ == "__main__":
    unittest.main()
