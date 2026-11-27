"""Turn a script into a timed, captioned storyboard MP4."""

import math
import re
import shutil

from engine.audio import alignment, estimate, fingerprint, narration, voice, wav_duration
from engine.characters import character_assets
from engine.core import load_config, production_lock, run, write_json
from engine.post import assemble
from engine.rendering import local_render
from engine.story import build_timeline, validate_schema


VOICES = {
    "aura-2-thalia-en": "Thalia",
    "aura-2-andromeda-en": "Andromeda",
    "aura-2-helena-en": "Helena",
    "aura-2-apollo-en": "Apollo",
    "aura-2-arcas-en": "Arcas",
    "aura-2-aries-en": "Aries",
}
STYLES = {
    "workshop": ("lab",),
    "roman": ("roman-yard", "roman-cutaway", "roman-test"),
    "outdoors": ("courtyard", "coast"),
}
SHOT_MOVES = ("reveal", "tracking", "close", "orbit", "dolly", "wide")
WORD = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*", re.UNICODE)


def script_from_text(title, text, style):
    paragraphs = [" ".join(part.split()) for part in re.split(r"\n\s*\n", text.strip()) if part.strip()]
    if len(paragraphs) == 1:
        sentences = re.split(r"(?<=[.!?])\s+", paragraphs[0])
        stride = max(1, math.ceil(len(sentences) / 6))
        paragraphs = [" ".join(sentences[i:i + stride]) for i in range(0, len(sentences), stride)]
    if not 1 <= len(paragraphs) <= 10:
        raise ValueError("Use up to 10 paragraphs, one per shot.")
    environments = STYLES[style]
    scenes = []
    for index, paragraph in enumerate(paragraphs):
        move = SHOT_MOVES[index % len(SHOT_MOVES)]
        environment = environments[min(len(environments) - 1, index * len(environments) // len(paragraphs))]
        scene = {
            "narration": paragraph,
            "visual": f"Milo demonstrates the current point with the prop as the camera makes a {move} move.",
            "environment": environment,
            "expression": "confused" if index == 0 else "happy" if index == len(paragraphs) - 1 else "neutral",
            "pose": "pointing" if index % 2 else "standing",
            "shot": move,
            "sound": "impact" if index == 0 else "click",
        }
        if style == "roman":
            scene["action"] = {"roman-yard": "inspect", "roman-cutaway": "grow", "roman-test": "seal"}[environment]
        scenes.append(scene)
    script = {"audience": "Short-form video viewers", "question": title,
              "research": [], "references": [], "scenes": scenes}
    validate_schema("script", script)
    return script


def estimated_timing(script, duration):
    text = narration(script)
    matches = list(WORD.finditer(text))
    weights = [max(2, len(match[0])) + (4 if text[match.end():match.end() + 1] in (".", "!", "?") else 0)
               for match in matches]
    if not weights:
        raise ValueError("Enter a script with at least one word.")
    unit = (duration - 0.35) / sum(weights)
    elapsed = 0.15
    words = []
    for match, weight in zip(matches, weights):
        end = elapsed + unit * weight
        words.append({"word": match[0], "punctuated_word": match[0], "start": elapsed,
                      "end": end, "confidence": 1.0})
        elapsed = end
    return {"duration": duration, "words": words, "alignment": alignment(text, words),
            "script_id": fingerprint(script), "source": "estimated"}


def fit_voice(directory, timing, duration, threads):
    target = directory / "narration.wav"
    adjusted = directory / "fitted.wav"
    ratio = timing["duration"] / (duration - 0.1)
    if not 0.5 <= ratio <= 2:
        raise ValueError("The spoken script is too short or long for this runtime. Adjust its length and try again.")
    run("ffmpeg", "-v", "error", "-y", "-threads", threads, "-i", target,
        "-af", f"atempo={ratio:.8f},apad", "-t", duration, "-ar", 48000, "-c:a", "pcm_s16le", adjusted)
    actual = wav_duration(adjusted.read_bytes())
    for word in timing["words"]:
        word["start"] = min(actual, word["start"] / ratio)
        word["end"] = min(actual, word["end"] / ratio)
    adjusted.replace(target)
    return {**timing, "duration": actual, "timing_method": "Aligned word times scaled with audio tempo"}


def render_preview(directory, payload, progress):
    cfg = load_config()
    video, audio = cfg["video"], cfg["audio"]
    duration, threads, fps = payload["duration"], video["threads"], video["fps"]
    script = script_from_text(payload["title"], payload["script"], payload["style"])
    with production_lock():
        write_json(directory / "script.json", script)
        if payload["narrated"]:
            progress("Generating and aligning narration")
            audio.update(voice=payload["voice"], pace=1.0, budget_usd=payload["estimate"])
            timing = voice(directory, script, audio, threads, duration)
            if payload["pace"] == "fit":
                timing = fit_voice(directory, timing, duration, threads)
        else:
            timing = estimated_timing(script, duration)
            run("ffmpeg", "-v", "error", "-y", "-threads", threads, "-f", "lavfi",
                "-i", "anullsrc=r=48000:cl=mono", "-t", duration, directory / "narration.wav")
        timeline = build_timeline(script, timing, fps, video["preview_size"])
        write_json(directory / "word_timestamps.json", timing)
        write_json(directory / "timeline.json", timeline)
        character_assets(directory / "assets", script["scenes"])
        progress("Rendering storyboard in Blender")
        middles = [(scene["start_frame"] + scene["end_frame"]) // 2 for scene in timeline["scenes"]]
        stills = directory / "stills"
        local_render(directory, middles, stills, threads, samples=2)
        progress("Assembling and checking MP4")
        track = storyboard_track(directory, timeline, middles, threads)
        shutil.copyfile(stills / f"frame-{middles[0]:06}.png", directory / "poster.png")
        try:
            return assemble(directory, timeline, timing, threads, video["font"],
                            directory / "preview.mp4", picture_track=track)
        finally:
            track.unlink(missing_ok=True)


def storyboard_track(directory, timeline, middles, threads):
    fps = timeline["fps"]
    width, height = timeline["size"]
    commands = ["ffmpeg", "-v", "error", "-y", "-filter_complex_threads", threads]
    filters = []
    for index, (scene, middle) in enumerate(zip(timeline["scenes"], middles)):
        commands.extend(["-threads", threads, "-i", directory / f"stills/frame-{middle:06}.png"])
        frames = scene["end_frame"] - scene["start_frame"] + 1
        shift = "0.42+0.16*on/" if index % 2 == 0 else "0.58-0.16*on/"
        zoom = f"1.01+0.08*on/{frames}" if index % 2 == 0 else f"1.09-0.08*on/{frames}"
        filters.append(f"[{index}:v]scale={width * 3}:{height * 3},zoompan=z='{zoom}':"
                       f"x='(iw-iw/zoom)*({shift}{frames})':y='(ih-ih/zoom)*0.48':"
                       f"d={frames}:s={width}x{height}:fps={fps},setsar=1,format=yuv420p[v{index}]")
    sources = "".join(f"[v{index}]" for index in range(len(middles)))
    filters.append(f"{sources}concat=n={len(middles)}:v=1:a=0[picture]")
    track = directory / "storyboard.mp4"
    run(*commands, "-filter_complex", ";".join(filters), "-map", "[picture]", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", 17, "-threads", threads, track, timeout=180)
    return track


def cost_bound(script, duration):
    return round(estimate(narration(script), duration * 2, load_config()["audio"]) + 0.00005, 5)
