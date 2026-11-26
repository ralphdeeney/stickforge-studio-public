import json
import math

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from .audio import fingerprint, tokens
from .core import ROOT, read_json, run


def validate_schema(name, value):
    try:
        Draft202012Validator(read_json(ROOT / "schemas" / f"{name}.json")).validate(value)
    except ValidationError as exc:
        raise ValueError(f"{name} at {exc.json_path}: {exc.message}") from None


def build_timeline(script, timing, fps, size):
    if timing.get("script_id") != fingerprint(script):
        raise ValueError("Word timings are stale for this script")
    words = timing["words"]
    duration = timing["duration"]
    frame_count = math.ceil(duration * fps)
    cameras = json.loads(run("node", ROOT / "engine/camera.mjs",
                             input=json.dumps(script["scenes"]), text=True, capture_output=True).stdout)
    starts = [1]
    cursor = 0
    mapping = timing["alignment"]["script_to_word"]
    for index, scene in enumerate(script["scenes"][:-1]):
        cursor += len(tokens(scene["narration"]))
        next_count = len(tokens(script["scenes"][index + 1]["narration"]))
        matched = next((mapping[str(k)] for k in range(cursor, cursor + next_count) if str(k) in mapping), None)
        if matched is None:
            raise ValueError(f"No transcript anchor for scene {index + 2}")
        starts.append(math.floor(words[matched]["start"] * fps) + 1)
    ends = [start - 1 for start in starts[1:]] + [frame_count]
    scenes = []
    script_offset = 0
    for index, (scene, camera, start, end) in enumerate(zip(script["scenes"], cameras, starts, ends)):
        if start > end:
            raise ValueError("Scene timing collapses at the selected frame rate")
        left, right = (start - 1) / fps, min(end / fps, duration)
        script_words = tokens(scene["narration"])
        cue_time = left + min(0.3, (right - left) / 2)
        if "cue_word" in scene:
            cue_word = scene["cue_word"].casefold()
            word_index = next((mapping[str(script_offset + i)] for i, word in enumerate(script_words)
                               if word == cue_word and str(script_offset + i) in mapping), None)
            if word_index is None:
                raise ValueError(f"No aligned transcript word {cue_word!r} in scene {index + 1}")
            cue_time = words[word_index]["start"]
        script_offset += len(script_words)
        scenes.append({
            **scene, "id": f"shot-{index + 1:02}", "start": left, "end": right,
            "start_frame": start, "end_frame": end,
            "words": [word for word in words if word["start"] < right and word["end"] > left],
            "character": "milo", "character_position": [-0.9, 0, 0],
            "prop": "mortar-sample" if scene["environment"].startswith("roman-") else "levitating-cube",
            "lighting": "warm key and teal fill",
            "camera": camera, "background_motion": "slow instrument rotation",
            "transition": "continuous" if index and scene["environment"] == scenes[-1]["environment"] else "cut",
            "sound_cues": [{"kind": scene["sound"], "time": cue_time}]
            if "sound" in scene else [],
        })
    timeline = {"fps": fps, "size": size, "frame_count": frame_count, "duration": duration, "scenes": scenes}
    validate_timeline(timeline)
    return timeline


def validate_timeline(timeline):
    validate_schema("timeline", timeline)
    previous = 0
    fps = timeline["fps"]
    ids = set()
    for scene in timeline["scenes"]:
        if scene["start_frame"] != previous + 1 or scene["end_frame"] < scene["start_frame"]:
            raise ValueError("Timeline frames must be contiguous")
        if scene["id"] in ids:
            raise ValueError("Duplicate scene ID")
        ids.add(scene["id"])
        start = (scene["start_frame"] - 1) / fps
        end = min(scene["end_frame"] / fps, timeline["duration"])
        if not (math.isclose(scene["start"], start) and math.isclose(scene["end"], end)
                and 0 <= scene["start"] < scene["end"] <= timeline["duration"]):
            raise ValueError("Invalid scene audio span")
        if any(not 0 <= word["start"] < word["end"] <= timeline["duration"] for word in scene["words"]):
            raise ValueError("A scene contains invalid word timing")
        if any(not start <= cue["time"] < end for cue in scene["sound_cues"]):
            raise ValueError("Sound cue falls outside its scene")
        previous = scene["end_frame"]
    if previous != timeline["frame_count"] or previous != math.ceil(timeline["duration"] * timeline["fps"]):
        raise ValueError("Timeline frame count disagrees with audio duration")
