import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    def run(*cmd, fail=""):
        result = subprocess.run(cmd, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        if fail:
            assert result.returncode and fail in result.stdout, result.stdout
        elif result.returncode:
            raise RuntimeError(result.stdout)
        else:
            print(result.stdout[-400:])

    Path(work, "series.json").write_text("{}")
    Path(work, "manifest.json").write_text(json.dumps(dict(duration_s=2, canonical_script="Moving bar",
        scenes=[dict(id="a",start_s=0,end_s=1), dict(id="b",start_s=1,end_s=2)])))
    template = (root/"templates/scene_base.template.html").read_text(encoding="utf-8")
    scene = template.split("window.__setTime =")[0] + """
    const widths = [];
    const fill = ctx.fillText.bind(ctx);
    ctx.fillText = (text,x,y) => {
        widths.push(x + ctx.measureText(text).width);
        fill(text,x,y);
    };
    drawSubtitle('Hero', 'The bridge is gone. We need another way across before sunset. ' + 'x'.repeat(80));
    if (widths.length < 4 || Math.max(...widths) > W-SAFE.right-26)
        throw Error('Subtitle overflow');
    ctx.fillText = fill;
    window.__setTime=t=>{
        ctx.fillStyle='teal';ctx.fillRect(0,0,W,H);
        ctx.fillStyle='orange';ctx.fillRect(400*t,0,200,H);
        drawSubtitle('Hero', 'The bridge is gone. We need another way across before sunset.');
    };
    window.__READY__ = true;
    </script></body></html>"""
    (work/"scene.html").write_text(scene, encoding="utf-8")
    pipeline = [sys.executable, "-B", root/"scripts/render_pipeline.py", "--series","series.json",
        "--manifest","manifest.json","--html","scene.html","--out-dir","build",
        "--zones",root/"templates/bg_zones.template.json","--mode"]
    config = json.loads((work/"manifest.json").read_text())
    for scene in config["scenes"]:
        scene["bg_zones"] = scene["id"] + ".json"
        zone = json.loads((root/"templates/bg_zones.template.json").read_text())
        if scene["id"] == "a":
            zone["colliders"] = []
        (work/scene["bg_zones"]).write_text(json.dumps(zone))
    (work/"manifest.json").write_text(json.dumps(config))
    route = dict(scene_id="b", points=[[400,1300],[700,1300]])
    (work/"route.json").write_text(json.dumps(route))
    audit = pipeline[:-2] + ["a.json","b.json","--routes","route.json","--mode","audit"]
    run(*audit, fail="[ROUTE_COLLISION]")
    route["scene_id"] = "a"
    (work/"route.json").write_text(json.dumps(route))
    run(*audit)
    pipeline = audit[:-1]
    full = [*pipeline,"full","--audio","test.wav","--mp4","test.mp4"]
    run(*full, fail="Run --mode snap")
    run(*pipeline,"snap")
    record = work/"build/previews/review.json"
    data = json.loads(record.read_text())
    assert set(data["files"]) == {"a","b"}
    run(*full, fail="missing review")
    # Synthetic fixture only. Simulate the visual review decision.
    record.write_text(json.dumps(dict(data,reviewed=["a","b"])))
    for length in (1,2):
        run("ffmpeg","-loglevel","error","-y","-f","lavfi","-i",f"sine=duration={length}:sample_rate=48000","test.wav")
        if length == 1:
            run(*full, fail="[MASTER]")
    run(*full,"--loudnorm")
    Path(work, "scene.html").write_text("changed")
    run(*full, fail="changed inputs")
