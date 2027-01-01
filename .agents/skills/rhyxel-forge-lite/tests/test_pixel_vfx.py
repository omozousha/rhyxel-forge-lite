import json
import unittest
from pathlib import Path
from subprocess import run

VFX_JS = Path(__file__).resolve().parents[1] / "scripts" / "pixel_vfx.js"


class PixelVFXTests(unittest.TestCase):
    def _run_node(self, code):
        res = run(["node", "-e", code], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)
        return json.loads(res.stdout)

    def test_exports_and_squash_physics(self):
        script = f"""
const vfx = require({json.dumps(str(VFX_JS))});
const exportsList = Object.keys(vfx).sort();
const neutralBefore = vfx.getLandingSquash(-0.1);
const mid = vfx.getLandingSquash(0.06, 0.22, 0.12);
const neutralAfter = vfx.getLandingSquash(0.30, 0.22, 0.12);
console.log(JSON.stringify({{ exportsList, neutralBefore, mid, neutralAfter }}));
"""
        data = self._run_node(script)
        for name in [
            "createPixelBuffer",
            "drawAfterimages",
            "drawCapeSway",
            "drawChromaticPunch",
            "drawFloorReflection",
            "drawPixelParticles",
            "drawShockRing",
            "drawSlashArc",
            "drawSpriteFX",
            "generateBurstParticles",
            "getBreathingSquash",
            "getLandingSquash",
        ]:
            self.assertIn(name, data["exportsList"])
        self.assertEqual(data["neutralBefore"], [1, 1])
        self.assertEqual(data["neutralAfter"], [1, 1])
        self.assertGreater(data["mid"][0], 1.0)
        self.assertLess(data["mid"][1], 1.0)

    def test_secondary_motion_helpers(self):
        script = f"""
const vfx = require({json.dumps(str(VFX_JS))});
const breath = vfx.getBreathingSquash(0.38, 0.65, 0.03);
let rects = 0;
const ctx = {{
  save() {{}},
  restore() {{}},
  fillRect() {{ rects++; }},
  set fillStyle(v) {{}}
}};
vfx.drawCapeSway(ctx, 100, 100, 120, 0.5, {{ segments: 5 }});
console.log(JSON.stringify({{ breath, rects }}));
"""
        data = self._run_node(script)
        self.assertGreater(data["breath"][1], 1.0)
        self.assertLess(data["breath"][0], 1.0)
        self.assertEqual(data["rects"], 10)

    def test_particles_and_draw_calls_are_deterministic(self):
        script = f"""
const vfx = require({json.dumps(str(VFX_JS))});
const p1 = vfx.generateBurstParticles({{ seed: 77, count: 6 }});
const p2 = vfx.generateBurstParticles({{ seed: 77, count: 6 }});
let rects = 0;
const ctx = {{
  save() {{}},
  restore() {{}},
  fillRect() {{ rects++; }},
  set fillStyle(v) {{}},
  set globalAlpha(v) {{}},
  get globalAlpha() {{ return 1; }}
}};
vfx.drawSlashArc(ctx, 100, 100, {{ progress: 0.6, steps: 10 }});
const slashRects = rects;
vfx.drawShockRing(ctx, 100, 140, 0.5, {{ segments: 12 }});
const ringRects = rects - slashRects;
vfx.drawPixelParticles(ctx, 100, 100, p1, 0.1, {{ floorY: 140 }});
const particleRects = rects - slashRects - ringRects;
console.log(JSON.stringify({{ same: JSON.stringify(p1) === JSON.stringify(p2), slashRects, ringRects, particleRects }}));
"""
        data = self._run_node(script)
        self.assertTrue(data["same"])
        self.assertGreater(data["slashRects"], 0)
        self.assertEqual(data["ringRects"], 12)
        self.assertGreater(data["particleRects"], 0)


if __name__ == "__main__":
    unittest.main()
