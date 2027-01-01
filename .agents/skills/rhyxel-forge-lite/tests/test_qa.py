import json
import sys
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import post_render_audit as audit
from scene_review import timeline


class Checks(unittest.TestCase):
    def test_ffmpeg_failure(self):
        with patch.object(audit, "run", return_value=CompletedProcess([], 1, stderr="failed")):
            self.assertTrue(audit.check_black_frames("x"))
            self.assertTrue(audit.check_freeze_frames("x")[0])
            self.assertTrue(audit.check_loudness("x")[0])

    def test_freeze_at_eof(self):
        log = "lavfi.freezedetect.freeze_start: 32.3"
        with patch.object(audit, "run", return_value=CompletedProcess([], 0, stderr=log)):
            self.assertTrue(audit.check_freeze_frames("x", [[32.3,32.65]], duration=60)[0])
            self.assertFalse(audit.check_freeze_frames("x", [[32.3,32.8]], duration=32.8)[0])

    def test_one_frame(self):
        self.assertIsNone(audit.duration_error(60 - 1/30, 60, "test"))
        self.assertTrue(audit.duration_error(60 + 2/30, 60, "test"))

    def test_short_video_hidden_by_audio(self):
        data = dict(format=dict(duration=60), streams=[
            dict(codec_type="video", codec_name="h264", width=1080, height=1920,
                 r_frame_rate="30/1", duration=54),
            dict(codec_type="audio", codec_name="aac", sample_rate=48000, duration=60)])
        with patch.object(audit, "run", return_value=CompletedProcess([], 0, stdout=json.dumps(data))):
            errors, _ = audit.check_streams("x", 60)
            self.assertEqual(len(errors), 1)
            self.assertIn("[VIDEO] duration", errors[0])

    def test_single_scene(self):
        self.assertEqual(timeline(dict(duration_s=1, scenes=[dict(id="a")]))["a"], [0,0.5,29/30])

    def test_invalid_scenes(self):
        for scene in [dict(id="b",start_s=1.1,end_s=2),dict(id="a",start_s=1,end_s=2),
                      dict(id="b"),dict(id="../b",start_s=1,end_s=2)]:
            with self.subTest(scene=scene), self.assertRaises(ValueError):
                timeline(dict(duration_s=2, scenes=[dict(id="a",start_s=0,end_s=1),scene]))
