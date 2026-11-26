import json

from .characters import character_assets
from .core import ROOT, run, write_json
from .story import validate_timeline


def benchmark_scene(directory, fps, size):
    """Build a geometry and camera test with no narration input."""
    directory.mkdir(parents=True, exist_ok=True)
    script = {
        "audience": "Render benchmark operators",
        "question": "Does the renderer support a moving camera and transparent textures?",
        "research": [],
        "references": [],
        "scenes": [{
            "narration": "Technical benchmark", "visual": "The camera moves past the character and floating cube.",
            "environment": "lab", "expression": "shocked", "pose": "pointing", "shot": "reveal",
        }],
    }
    shot = script["scenes"][0]
    cameras = json.loads(run("node", ROOT / "engine/camera.mjs",
                             input=json.dumps([shot]), text=True, capture_output=True).stdout)
    scene = {
        **shot, "id": "shot-01", "start": 0, "end": 2,
        "start_frame": 1, "end_frame": 2 * fps, "words": [],
        "character": "milo", "character_position": [-0.9, 0, 0],
        "prop": "levitating-cube", "lighting": "warm key and teal fill",
        "camera": cameras[0], "background_motion": "slow instrument rotation",
        "transition": "cut", "sound_cues": [],
    }
    timeline = {"fps": fps, "size": size, "frame_count": 2 * fps, "duration": 2, "scenes": [scene]}
    validate_timeline(timeline)
    write_json(directory / "script.json", script)
    write_json(directory / "timeline.json", timeline)
    character_assets(directory / "assets", [shot])
    return timeline
