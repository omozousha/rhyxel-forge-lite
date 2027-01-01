import json
import sys
import tempfile
import unittest
from pathlib import Path
from subprocess import run

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import sprite_audit

VFX_JS = SCRIPTS / "pixel_vfx.js"


class Iso8AndAutoActionsTests(unittest.TestCase):
    def test_iso8_and_mirror5_prompts(self):
        cfg = {"race": "human", "appearance_lock": "navy hair", "outfit_lock": "cloak", "mother_ref": "refs/aru.png"}
        p8 = sprite_audit.build_iso8_turnaround_prompt("Aru", cfg, "forest", mirror_5=False)
        self.assertIn("4 columns x 2 rows", p8)
        self.assertIn("refs/aru.png", p8)
        for d in sprite_audit.ISO_DIRECTIONS_8:
            self.assertIn(f": {d} —", p8)

        p5 = sprite_audit.build_iso8_turnaround_prompt("Aru", cfg, "forest", mirror_5=True)
        self.assertIn("5 columns x 1 row", p5)
        self.assertNotIn("Cell 5:", p5)

    def test_action_prompt_specialized_and_custom(self):
        cfg = {"race": "elf", "mother_ref": "refs/lyra.png"}
        p_jump = sprite_audit.build_action_prompt("Lyra", cfg, "jump", "combat")
        self.assertIn("3 columns x 2 rows", p_jump)
        self.assertIn("apex hang", p_jump)

        p_fly = sprite_audit.build_action_prompt("Lyra", cfg, "fly", "sky")
        self.assertIn("2 columns x 2 rows", p_fly)
        self.assertIn("hover lean forward", p_fly)

        p_custom = sprite_audit.build_action_prompt("Lyra", cfg, "sit_meditate", "temple")
        self.assertIn("SIT_MEDITATE", p_custom)
        self.assertIn("2 columns x 2 rows", p_custom)

    def test_build_generation_jobs_and_cli_emit_jobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            series = {
                "characters": {
                    "Aru": {
                        "race": "human",
                        "mother_ref": "refs/aru.png",
                        "sprite_sheets": [
                            {"id": "base", "path": "", "cols": 4, "rows": 1, "actions": ["idle", "walk"]}
                        ],
                    }
                }
            }
            manifest = {
                "episode": "ep_test",
                "require_iso8": True,
                "scenes": [
                    {
                        "id": "s1",
                        "context": "forest",
                        "actors": [{"name": "Aru", "required_actions": ["jump", "fly"]}],
                    }
                ],
            }
            jobs = sprite_audit.build_generation_jobs(series, manifest)
            kinds_actions = [(j["kind"], j["action"]) for j in jobs]
            self.assertIn(("iso8_turnaround", "iso8_turnaround"), kinds_actions)
            self.assertIn(("missing_action", "jump"), kinds_actions)
            self.assertIn(("missing_action", "fly"), kinds_actions)
            for j in jobs:
                self.assertIn("pixel_forge_qa.py", j["recommended_qa_cmd"])
                self.assertEqual(j["mother_ref"], "refs/aru.png")

            sp = tdir / "series.json"
            mp = tdir / "manifest.json"
            jp = tdir / "jobs.json"
            sp.write_text(json.dumps(series), encoding="utf-8")
            mp.write_text(json.dumps(manifest), encoding="utf-8")
            res = run(
                [sys.executable, str(SCRIPTS / "sprite_audit.py"),
                 "--series", str(sp), "--manifest", str(mp),
                 "--emit-jobs", str(jp), "--mirror-5"],
                capture_output=True, text=True,
            )
            self.assertTrue(jp.exists(), res.stdout + res.stderr)
            payload = json.loads(jp.read_text(encoding="utf-8"))
            self.assertEqual(len(payload["jobs"]), 3)
            iso_job = next(j for j in payload["jobs"] if j["kind"] == "iso8_turnaround")
            self.assertTrue(iso_job["mirror_5"])
            self.assertEqual(iso_job["grid"], [5, 1])

    def test_get_direction8_runtime_helper(self):
        script = f"""
const vfx = require({json.dumps(str(VFX_JS))});
const full = {{
  S: vfx.getDirection8(0, 10),
  SW: vfx.getDirection8(-10, 10),
  W: vfx.getDirection8(-10, 0),
  NW: vfx.getDirection8(-10, -10),
  N: vfx.getDirection8(0, -10),
  NE: vfx.getDirection8(10, -10),
  E: vfx.getDirection8(10, 0),
  SE: vfx.getDirection8(10, 10),
}};
const m5 = {{
  W: vfx.getDirection8(-10, 0, {{ mode: '5mirror' }}),
  E: vfx.getDirection8(10, 0, {{ mode: '5mirror' }}),
  SW: vfx.getDirection8(-10, 10, {{ mode: '5mirror' }}),
  S: vfx.getDirection8(0, 10, {{ mode: '5mirror' }}),
}};
console.log(JSON.stringify({{ full, m5 }}));
"""
        res = run(["node", "-e", script], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        for d in sprite_audit.ISO_DIRECTIONS_8:
            self.assertEqual(data["full"][d]["dir"], d)
            self.assertFalse(data["full"][d]["flip"])
        self.assertTrue(data["m5"]["W"]["flip"])
        self.assertEqual(data["m5"]["W"]["baseDir"], "E")
        self.assertEqual(data["m5"]["W"]["row"], data["m5"]["E"]["row"])
        self.assertTrue(data["m5"]["SW"]["flip"])
        self.assertEqual(data["m5"]["SW"]["baseDir"], "SE")
        self.assertFalse(data["m5"]["S"]["flip"])


if __name__ == "__main__":
    unittest.main()
