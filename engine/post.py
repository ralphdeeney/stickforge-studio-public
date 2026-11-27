import json
import math
import re

from PIL import Image, ImageDraw

from .core import run, write_json


def ass_time(seconds):
    value = round(seconds * 100)
    return f"{value // 360000}:{value // 6000 % 60:02}:{value // 100 % 60:02}.{value % 100:02}"


def captions(path, words, size, font, *, group=2, highlight="6FE5FF"):
    width, height = size
    if group not in (1, 2) or not re.fullmatch(r"[0-9A-Fa-f]{6}", highlight):
        raise ValueError("Caption group must be 1 or 2 and highlight must be six hex digits")
    if any(char in font for char in (",", "\r", "\n")):
        raise ValueError("Invalid ASS font")
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{font},{round(width * 0.082)},&H00F9F5EC,&H00F9F5EC,&H001E2328,&H00252525,-1,0,0,0,100,100,0,0,1,{max(2, round(width / 135))},1,2,{width // 9},{width // 9},{height // 7},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    last_end = 0
    for offset in range(0, len(words), group):
        batch = words[offset:offset + group]
        for active, word in enumerate(batch):
            start, end = word["start"], word["end"]
            if not 0 <= last_end <= start < end:
                raise ValueError("Captions must follow ordered word timestamps")
            last_end = end
            if ass_time(start) == ass_time(end):
                continue
            labels = [re.sub(r"[{}\\\r\n]", "", item["punctuated_word"]).upper() for item in batch]
            labels[active] = "{\\c&H" + highlight + "&}" + labels[active] + "{\\r}"
            lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Main,,0,0,0,,"
                         "{\\fscx92\\fscy92\\t(0,95,\\fscx100\\fscy100)}" + " ".join(labels))
    path.write_text(header + "\n".join(lines) + "\n")


def contact_sheet(paths, target):
    paths = list(paths)
    cols = min(len(paths), 4)
    sheet = Image.new("RGB", (cols * 186, math.ceil(len(paths) / cols) * 346), "#1a272f")
    draw = ImageDraw.Draw(sheet)
    for index, path in enumerate(paths):
        with Image.open(path) as frame:
            frame.thumbnail((174, 310))
            x, y = index % cols * 186, index // cols * 346
            sheet.paste(frame, (x + 6, y + 6))
            draw.text((x + 10, y + 325), path.stem, fill="#fff3da")
    sheet.save(target)


def shot_review(timeline, fingerprint):
    """Build the shot ledger before rendering its review stills."""
    report = {
        "render_input_sha256": fingerprint,
        "review_status": "pending",
        "contact_sheet": "contact-sheet.png",
        "shots": [],
    }
    for scene in timeline["scenes"]:
        first, last = scene["start_frame"], scene["end_frame"]
        stills = {
            label: {"frame": frame, "path": f"preview/frame-{frame:06}.png"}
            for label, frame in (("entry", first), ("middle", (first + last) // 2), ("exit", last))
        }
        report["shots"].append({
            "id": scene["id"],
            "start": scene["start"],
            "end": scene["end"],
            "narration": scene["narration"],
            "visual_intent": scene["visual"],
            "character": scene["character"],
            "expression": scene["expression"],
            "pose": scene.get("pose", "standing"),
            "prop": scene["prop"],
            "camera_move": scene["shot"],
            "transition_in": scene["transition"],
            "caption_words": scene["words"],
            "sound_cues": scene["sound_cues"],
            "stills": stills,
        })
    return report


SOUNDS = {
    "click": (840, .10), "pop": (360, .16), "chime": (1047, .48), "whoosh": (220, .32),
    "impact": (95, .19), "footsteps": (130, .14), "coins": (1650, .24), "door": (155, .37),
    "water": (480, .31), "wind": (190, .48), "crowd": (115, .50), "comedic": (390, .32),
}


def assemble(directory, timeline, timing, threads, font, output, music=None, *, picture_track=None):
    size, fps, duration = (timeline[key] for key in ("size", "fps", "duration"))
    captions(directory / "captions.ass", timing["words"], size, font)
    args = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-filter_threads", threads, "-filter_complex_threads",
            threads, "-threads", threads]
    if picture_track is None:
        args.extend(["-framerate", fps, "-i", "frames/frame-%06d.png"])
    else:
        args.extend(["-i", picture_track.resolve()])
    args.extend(["-i", "narration.wav"])
    filters = ["[1:a]apad[voice]"]
    mix = ["[voice]"]
    n = 2
    for scene in timeline["scenes"]:
        for cue in scene["sound_cues"]:
            freq, sound_duration = SOUNDS[cue["kind"]]
            args.extend(["-f", "lavfi", "-i", f"sine=frequency={freq}:duration={sound_duration}:sample_rate=48000"])
            delay = round(cue["time"] * 1000)
            filters.append(f"[{n}:a]afade=t=out:st=0.025:d={sound_duration - .025},"
                           f"volume=0.55,adelay={delay}[s{n}]")
            mix.append(f"[s{n}]")
            n += 1
    if music:
        args.extend(["-stream_loop", "-1", "-i", music.resolve()])
        filters[0] = "[1:a]apad,asplit[voice][duck]"
        filters.append(f"[{n}:a]volume=0.15,apad[music];[music][duck]sidechaincompress=threshold=0.025:ratio=8[bed]")
        mix.append("[bed]")
    filters.append("".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first,alimiter=limit=0.9:level=false[a]")
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix(".partial.mp4")
    try:
        run(*args, "-filter_complex", ";".join(filters), "-vf", "ass=captions.ass",
            "-map", "0:v:0", "-map", "[a]", "-t", f"{timeline['frame_count'] / fps:.8f}",
            "-c:v", "libx264", "-threads", threads, "-pix_fmt", "yuv420p", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", partial.resolve(), cwd=directory)
        report = validate_video(partial, size, fps, duration, timeline["frame_count"], threads)
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)
    write_json(output.with_suffix(".qa.json"), report)
    return report


def validate_video(path, size, fps, duration, frames, threads):
    probe = json.loads(run("ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path,
                           capture_output=True).stdout)
    videos = [s for s in probe["streams"] if s["codec_type"] == "video"]
    audios = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audios) != 1:
        raise ValueError("Expected exactly one audio and one video stream")
    video, audio = videos[0], audios[0]
    if ([video["width"], video["height"]] != size or video["avg_frame_rate"] != f"{fps}/1"
            or video["codec_name"] != "h264" or video["pix_fmt"] != "yuv420p"
            or audio["codec_name"] != "aac" or int(video["nb_frames"]) != frames
            or abs(float(audio["duration"]) - duration) > 0.08
            or abs(float(probe["format"]["duration"]) - duration) > 0.08):
        raise ValueError("Encoded MP4 does not match the expected timeline or format")
    decoded = run("ffmpeg", "-nostdin", "-v", "info", "-xerror", "-threads", threads,
                  "-filter_threads", threads, "-i", path, "-af", "volumedetect",
                  "-vf", "scale=180:320:flags=area,freezedetect=n=-60dB:d=0.25",
                  "-f", "null", "-", text=True, capture_output=True).stderr
    mean = re.search(r"mean_volume: (-?[0-9.]+) dB", decoded)
    peak = re.search(r"max_volume: (-?[0-9.]+) dB", decoded)
    freezes = []
    open_start = None
    actual_duration = float(probe["format"]["duration"])
    for event, second in re.findall(r"lavfi\.freezedetect\.freeze_(start|end): ([0-9.]+)", decoded):
        if event == "start":
            open_start = float(second)
        elif open_start is not None:
            freezes.append({"start": open_start, "end": float(second)})
            open_start = None
    if open_start is not None:
        freezes.append({"start": open_start, "end": actual_duration})
    return {"width": size[0], "height": size[1], "fps": fps, "duration": actual_duration,
            "frames": frames, "video": "h264", "audio": "aac", "pixel_format": "yuv420p", "decoded": True,
            "audio_mean_dbfs": float(mean[1]) if mean else None,
            "audio_peak_dbfs": float(peak[1]) if peak else None, "near_static_intervals": freezes}
