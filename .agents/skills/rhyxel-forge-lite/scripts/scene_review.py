"""Scene timing, spatial routing and visual review records."""
import hashlib
import json
import math
import re
from pathlib import Path

from validate_scene import extract_html_routes


def timeline(manifest):
    duration = manifest["duration_s"]
    scenes = manifest["scenes"]
    if not scenes or not math.isfinite(duration) or duration <= 0:
        raise ValueError("Expected scenes and a positive duration_s")
    threshold = manifest.get("freeze_min_s", 0.45)
    if not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("freeze_min_s must be positive")
    times = {}
    cursor = 0
    for scene in scenes:
        key = scene["id"]
        if not re.fullmatch(r'[A-Za-z0-9_-]+', key) or key.lower() in {k.lower() for k in times}:
            raise ValueError(f"Invalid or duplicate scene id: {key}")
        start = scene.get("start_s", 0 if len(scenes) == 1 else None)
        end = scene.get("end_s", duration if len(scenes) == 1 else None)
        if start != cursor or end is None or not end - start >= 1/30 - 1e-9:
            raise ValueError(f"{key}: check contiguous start_s/end_s (minimum one frame)")
        first = math.ceil(start * 30 - 1e-9)
        last = min(math.ceil(end * 30 - 1e-9), math.floor(duration * 30 + 0.5)) - 1
        if last < first:
            raise ValueError(f"{key}: no rendered frames")
        times[key] = [first / 30, ((first + last + 1) // 2) / 30, last / 30]
        cursor = end
    if cursor != duration:
        raise ValueError("Last scene must end at duration_s")
    return times


def route_groups(args, scenes):
    groups = {z: [] for z in args.zones}
    if len(groups) == 1:
        return groups
    by_name = {Path(z).name: z for z in groups}
    if len(by_name) != len(groups):
        raise ValueError("Use distinct zone filenames")
    mapping = {}
    for scene in scenes:
        name = Path(scene.get("bg_zones", "")).name
        if name not in by_name:
            raise ValueError(f"Missing --zones entry for scene {scene['id']}: {name}")
        mapping[scene["id"]] = by_name[name]
    if extract_html_routes(args.html):
        raise ValueError("Multiple zones: declare literal followRoute paths in zone files and use named paths in HTML")
    if args.routes:
        routes = json.loads(Path(args.routes).read_text(encoding="utf-8"))
        for route in routes if isinstance(routes, list) else [routes]:
            zone = mapping.get(route.get("scene_id"))
            if not zone:
                raise ValueError("Every external route needs a valid scene_id with multiple zones")
            groups[zone].append(route)
    return groups


def review(args, times, create=False):
    from PIL import Image
    root = Path(args.out_dir)
    folder = root / "previews"
    record = folder / "review.json"
    if create:
        folder.mkdir(parents=True, exist_ok=True)
        data = {"reviewed": [], "files": {}}
    elif record.is_file():
        data = json.loads(record.read_text(encoding="utf-8"))
    else:
        raise ValueError("Run --mode snap and inspect scene previews first")
    source = hashlib.sha256()
    for path in [args.html, args.manifest, args.series, *args.zones, args.routes]:
        if path:
            source.update(hashlib.sha256(Path(path).read_bytes()).digest())
    for i, key in enumerate(times):
        target = folder / f"scene_{key}.jpg"
        if create:
            strip = Image.new("RGB", (1080, 1000))
            for j in range(3):
                with Image.open(root / "snaps" / f"snap_{3*i+j+1:04}.jpg") as image:
                    strip.paste(image.resize((360, 640)), (360*j, 0))
                    if j == 1:
                        crop = args.scenes[i].get("preview_crop", [270, 780, 810, 1140])
                        strip.paste(image.crop(crop).resize((540, 360)), (270, 640))
            strip.save(target, quality=95)
        digest = source.copy()
        digest.update(target.read_bytes())
        if create:
            data["files"][key] = digest.hexdigest()
        elif (not isinstance(data.get("reviewed"), list) or key not in data["reviewed"]
              or data["files"].get(key) != digest.hexdigest()):
            raise ValueError(f"{key}: missing review or changed inputs. Check {record}")
    if create:
        record.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"Inspect every preview, then add approved scene IDs to reviewed in {record}")
