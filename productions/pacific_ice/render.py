"""Render the Pacific ice short from the recorded narration and word timings."""

import bisect
import functools
import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from engine.core import ROOT, load_config, production_lock, read_json, write_json
from engine.post import assemble
from engine.story import build_timeline


W, H = 540, 960
DARK = "#071c29"
ICE = "#d9faef"
MINT = "#81e4db"
WARM = "#ff9f68"
MUTED = "#accbd1"
FONT = Path("/usr/share/fonts/truetype/dejavu")


@functools.lru_cache
def font(size, bold=False):
    return ImageFont.truetype(str(FONT / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


@functools.lru_cache
def gradient(top, bottom):
    colors = [tuple(bytes.fromhex(color.lstrip("#"))) for color in (top, bottom)]
    image = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(image)
    for y in range(H):
        amount = y / (H - 1)
        color = tuple(round(a + (b - a) * amount) for a, b in zip(*colors))
        draw.line((0, y, W, y), fill=color)
    return image


def canvas(top, bottom):
    image = gradient(top, bottom).copy()
    return image, ImageDraw.Draw(image)


def label(draw, x, y, text, color=ICE):
    draw.text((x, y), text, font=font(19, True), fill=color)


def title(draw, text, detail=None, y=102):
    for line in text.split("\n"):
        draw.text((32, y), line, fill=ICE, font=font(46, True), stroke_width=1, stroke_fill=DARK)
        y += 53
    if detail:
        draw.text((34, y + 4), detail, fill=MUTED, font=font(19))


def pill(draw, x, y, text, color=MINT):
    f = font(16, True)
    size = int(f.getlength(text)) + 26
    draw.rounded_rectangle((x, y, x + size, y + 32), radius=7, fill=DARK, outline=color, width=1)
    draw.text((x + 13, y + 6), text, font=f, fill=color)


def smooth(value):
    value = min(1, max(0, value))
    return value * value * (3 - 2 * value)


def disc(draw, x, y, r, color, outline=None, width=1):
    draw.ellipse((x - r, y - r, x + r, y + r), fill=color, outline=outline, width=width)


def arrow(draw, points, color, width=3, size=10):
    if len(points) < 2:
        return
    draw.line(points, fill=color, width=width, joint="curve")
    a, b = points[-2:]
    angle = math.atan2(b[1] - a[1], b[0] - a[0])
    wings = [(b[0] - size * math.cos(angle + off), b[1] - size * math.sin(angle + off))
             for off in (-0.58, 0.58)]
    draw.polygon((b, *wings), fill=color)


def seeded(count, seed):
    rng = random.Random(seed)
    return tuple((rng.random(), rng.random(), rng.random()) for _ in range(count))


DUST = seeded(90, 83)
WATER = seeded(62, 305)
ICE_COLORS = ("#91c9ce", "#a7e1db", "#76aeb9", "#caece5", "#bce5df")


def waves(draw, time, horizon, bottom=895, color="#326f86"):
    for index, (u, v, w) in enumerate(WATER):
        y = horizon + (bottom - horizon) * v ** 1.5
        x = (u * (W + 150) + time * (20 + v * 50)) % (W + 150) - 75
        length = (7 + v * 72) * (0.45 + w)
        dy = 2 + 3 * v
        points = [(x + k * length / 10, y + math.sin(k * 0.72 + time * 2 + index) * dy) for k in range(11)]
        draw.line(points, fill=color if index % 5 else "#82bcc2", width=1 if v < .6 else 2)


def ranger(draw, x, y, cast):
    """Original cliff explorer in a coral parka and yellow snow goggles."""
    draw.line((x - 12, y + 37, x - 24, y + 96, x - 44, y + 102), fill="#14252b", width=17)
    draw.line((x + 11, y + 42, x + 24, y + 92, x + 44, y + 92), fill="#203540", width=16)
    draw.polygon(((x - 31, y + 6), (x + 27, y + 7), (x + 21, y + 56), (x - 20, y + 63)), fill="#e96f4e")
    draw.line((x, y + 19, x - 3, y + 54), fill="#8b3f42", width=3)
    draw.polygon(((x - 29, y + 10), (x - 38, y + 35), (x - 25, y + 58), (x - 12, y + 52),
                  (x - 21, y + 35), (x - 9, y + 18)), fill="#ff9a66")
    arm = x + 76 * cast
    hand_y = y + 48 - 27 * cast
    draw.line((x + 15, y + 18, arm, hand_y), fill="#ff9a66", width=17)
    disc(draw, arm + 7, hand_y, 8, "#fff0c3")
    disc(draw, x, y - 13, 29, "#f68b61", outline="#683340", width=3)
    draw.rounded_rectangle((x - 19, y - 22, x + 22, y - 2), radius=8, fill="#302e3c")
    draw.rounded_rectangle((x + 1, y - 20, x + 21, y - 7), radius=5, fill="#ffe197")
    draw.line((x + 7, y - 18, x + 14, y - 9), fill="#fff0ce", width=2)
    return arm + 9, hand_y


def coast(p, t):
    image, d = canvas("#102635", "#225c70")
    sunx = 405 - p * 33
    disc(d, sunx, 315, 45, "#fa9d77")
    d.polygon(((0, 403), (75, 382), (167, 392), (262, 373), (333, 397), (540, 385),
               (540, 960), (0, 960)), fill="#174456")
    d.polygon(((0, 403), (120, 412), (221, 412), (340, 407), (540, 409),
               (540, 960), (0, 960)), fill="#145368")
    waves(d, t, 414, color="#46889a")
    d.polygon(((0, 568), (38, 545), (109, 569), (157, 604), (185, 617), (131, 701),
               (76, 799), (0, 847)), fill="#11282e")
    d.polygon(((0, 568), (38, 545), (109, 569), (157, 604), (185, 617), (135, 638),
               (58, 599), (0, 610)), fill="#456566")
    d.line(((0, 638), (72, 637), (112, 664), (148, 664)), fill="#26494e", width=4)
    pulse = smooth((p - .45) / .55)
    hand_x, hand_y = ranger(d, 99 + 6 * p, 451 + 3 * math.sin(t * 2), .46 + .52 * pulse)
    if pulse > 0:
        for k in range(3):
            radius = ((pulse + k * .21) % 1) * 185 + 4
            d.arc((268 - radius, 638 - radius * .44, 268 + radius, 638 + radius * .44),
                  4, 357, fill=MINT if k == 0 else "#4e9da8", width=3)
        d.line(((hand_x, hand_y), (229, 548), (268, 638)), fill=ICE, width=3)
        for u, v, w in DUST[:36]:
            x = hand_x + (90 + 118 * u) * pulse
            y = hand_y + (170 * u + (v - .5) * 95) * pulse
            disc(d, x, y, 1 + 3 * w, MINT)
    pill(d, 33, 55, "THE PACIFIC")
    title(d, "What if the\nPacific froze?")
    return image


def ice_cell(ix, iy, width=57, height=54, offset=0):
    x = ix * width + offset + (iy % 2) * height * .52
    y = iy * height
    seed = (ix * 37 + iy * 23) % 13
    return ((x - 4, y + 13), (x + 12 + seed, y - 8), (x + 48, y - 3), (x + 58, y + 24),
            (x + 35 + seed / 2, y + 53), (x + 5, y + 46))


def overhead(p, t):
    image, d = canvas("#113143", "#073041")
    waves(d, t, 204, color="#296a80")
    front = 320 + smooth(p) * 775
    for row in range(-1, 19):
        for col in range(-2, 11):
            drift = -12 * p + 7 * math.sin(t * 1.8 + row * .46)
            points = ice_cell(col, row, offset=drift)
            score = points[0][1] + points[0][0] * .53 + 26 * math.sin(row * 1.4 + col * .7)
            if score >= front:
                continue
            color = ICE_COLORS[(row * 3 + col * 11) % len(ICE_COLORS)]
            d.polygon(points, fill=color, outline="#244e60", width=2)
            if score > front - 63:
                d.line((*points, points[0]), fill=ICE, width=2)
            if (row + col * 3) % 5 == 0:
                d.line((points[0], points[4], points[2]), fill="#6da4ae", width=1)
    d.rectangle((0, 0, W, 270), fill="#0a2636")
    pill(d, 33, 55, "SURFACE FREEZE")
    title(d, "≈ −1.9 °C", "Typical seawater freezing point", y=123)
    d.line((33, 228, 507, 228), fill="#2d5768", width=2)
    for x in range(33, 508, 34):
        d.line((x, 228, x, 237), fill="#2d5768", width=2)
    return image


def fish(draw, x, y, size, color, direction=1):
    trail = x - direction * size * .75
    draw.polygon(((trail, y), (trail - direction * size * .67, y - size * .43),
                  (trail - direction * size * .61, y + size * .43)), fill=color)
    draw.ellipse((x - size, y - size * .38, x + size, y + size * .38), fill=color)
    disc(draw, x + direction * size * .59, y - size * .06, size * .095, DARK)


def ice_lid(draw, y, thickness=53):
    pts = [(x, y + 5 * math.sin(x * .052) + 8 * math.cos(x * .024)) for x in range(-10, W + 20, 17)]
    lower = [(x, yy + thickness + 6 * math.sin(x * .08)) for x, yy in reversed(pts)]
    draw.polygon((*pts, *lower), fill="#96ccd0", outline="#e6fff1", width=3)
    for x, yy in pts[::3]:
        draw.line(((x, yy + 4), (x + 9, yy + thickness * .55), (x + 4, yy + thickness - 2)),
                  fill="#557f92", width=2)


def cutaway(p, t):
    image, d = canvas("#0d354a", "#061b32")
    for u, v, w in DUST:
        x = (u * W + t * (3 + w * 10)) % W
        y = 289 + (v * 470 + 10 * math.sin(t + u * 9)) % 470
        disc(d, x, y, 1 + 1.5 * w, "#327388")
    for i in range(13):
        u, v, w = WATER[i]
        x = (u * 685 + t * (19 + 30 * w)) % 685 - 72
        fish(d, x, 470 + v * 245 + math.sin(t * 2 + i) * 19, 7 + 13 * w,
             "#85b3b5" if i % 3 else "#e3ad85")
    ice_lid(d, 223)
    if p > .29:
        strength = smooth((p - .29) * 6)
        for i, x in enumerate((77, 167, 265, 355, 465)):
            points = [(x + math.sin(k * .26 + t * 2 + i) * k * .59,
                       283 + k * 5.2) for k in range(int(32 * strength))]
            arrow(d, points, "#8ee0d1", 2, 8)
            for u, v, w in DUST[i * 7:i * 7 + 7]:
                fall = ((v + t * .65) % 1) * 156 * strength
                disc(d, x + (u - .5) * fall * .51, 276 + fall, 1 + 2 * w, MINT)
    pill(d, 33, 55, "UNDER THE ICE")
    title(d, "Still liquid", y=106)
    pill(d, 36, 294, "SALTIER WATER SINKS" if p > .31 else "FLOATING ICE LID")
    if p > .72:
        pill(d, 303, 161, "SLOWS HEAT LOSS")
    return image


def depth(p, t):
    image, d = canvas("#123d54", "#050f21")
    center = 284 + 26 * math.sin(p * math.pi)
    for i in range(8):
        offset = i * 17
        d.line(((0, 392 + offset), (93, 478 + offset), (131, 592 + offset),
                (205, 750 + offset), (363, 765 + offset), (425, 584 + offset),
                (455, 468 + offset), (540, 413 + offset)), fill="#194050", width=2)
    d.polygon(((0, 544), (72, 595), (143, 734), (239, 777), (357, 787),
               (447, 652), (540, 568), (540, 960), (0, 960)), fill="#081825")
    ice_lid(d, 210, 34)
    for i in range(5):
        x = 153 + i * 63
        shift = (t * 74 + i * 75) % 352
        arrow(d, [(x + 12 * math.sin(q * .37 + i + t), 650 - shift - q * 6) for q in range(10)],
              WARM if i % 2 else "#ab756b", 3, 9)
    slider = 268 + 460 * smooth(p)
    d.line((67, 274, 67, 738), fill="#7bb5c0", width=2)
    for k in range(5):
        yy = 274 + k * 116
        d.line((60, yy, 75, yy), fill=MINT, width=2)
        d.text((82, yy - 8), f"{k} km", fill=MUTED, font=font(14))
    d.rounded_rectangle((center - 40, slider - 13, center + 40, slider + 13), radius=13,
                        fill=WARM, outline="#ffd1a0", width=2)
    d.polygon(((center + 38, slider - 5), (center + 131, slider - 30),
               (center + 133, slider + 25), (center + 39, slider + 6)), fill="#397583")
    disc(d, center + 14, slider, 6, "#c2f4ec", "#284959", 2)
    pill(d, 33, 55, "THE HEAT PROBLEM")
    title(d, "4 km deep", "Pacific average", y=106)
    return image


def ship(draw, x, y):
    draw.polygon(((x, y - 65), (x + 19, y - 47), (x + 25, y + 58),
                  (x - 24, y + 58), (x - 23, y - 46)), fill="#f7dfc4", outline=DARK, width=3)
    for i in range(3):
        for k in range(2):
            xx = x - 17 + k * 19
            yy = y - 30 + i * 23
            draw.rounded_rectangle((xx, yy, xx + 15, yy + 18), radius=2,
                                   fill=("#b84c48", "#e28453", "#286979")[(i + k) % 3])
    draw.rectangle((x - 17, y + 41, x + 17, y + 54), fill="#286979")


def shipping(p, t):
    image, d = canvas("#0e3448", "#10374e")
    waves(d, t, 190, 940, "#286277")
    if p < .60:
        for i in range(22):
            u, v, w = DUST[i]
            x = u * W
            y = 296 + v * 86 + math.sin(t * 2 + i) * 9
            d.polygon(((x - 30, y + 7), (x - 11, y - 23), (x + 26, y - 20),
                       (x + 42, y + 14), (x - 5, y + 27)), fill=ICE_COLORS[i % 5], outline="#e3f7ed")
        x = 270 - 31 * smooth(p)
        y = 695 - 204 * smooth(p / .43)
        for i in range(5):
            spread = 10 + 7 * i
            d.line(((x - spread, y + 62 + 15 * i), (x, y + 55 + 12 * i),
                    (x + spread, y + 62 + 15 * i)), fill="#61a1b1", width=2)
        ship(d, x, y)
        pill(d, 33, 55, "AT THE SURFACE")
        title(d, "Shipping stalls")
        return image
    melt = smooth((p - .60) / .40)
    for i in range(7):
        x = 15 + i * 89
        dx = (i - 3) * melt * 37
        y = 389 + (i % 3) * 17 + melt * (i % 2) * 58
        d.polygon(((x + dx, y - 31), (x + dx + 58, y - 38), (x + dx + 83, y + 11),
                   (x + dx + 42, y + 65), (x + dx - 8, y + 35)), fill=ICE_COLORS[i % 5], outline=ICE, width=2)
    for i in range(4):
        yy = 505 + i * 49
        x = (t * 90 + i * 76) % 570 - 70
        points = [(x + k * 10, yy + 20 * math.sin(k * .19 + i + t)) for k in range(16)]
        arrow(d, points, WARM, 4, 13)
    pill(d, 33, 55, "AFTER THE FREEZE")
    title(d, "Heat returns", "Warmer water melts ice from below")
    return image


def finale(p, t):
    image, d = canvas("#112e41", "#0c4355")
    waves(d, t, 284, color="#367990")
    separation = 30 + 123 * smooth(p)
    for row in range(6, 15):
        y = row * 53
        for col in range(-2, 11):
            x = col * 56 + (row % 2) * 25
            center = 255 + 34 * math.sin(y * .022 + p)
            if abs(x - center) <= separation * (.35 + (y / H) * .68):
                continue
            points = ice_cell(col, row, offset=(-14 if x < center else 14) * p)
            d.polygon(points, fill=ICE_COLORS[(row * 3 + col) % 5], outline="#2a6273", width=2)
    for u, v, w in WATER[:19]:
        x = 260 + (u - .5) * separation * 1.2
        y = 375 + (v * 370 + t * 17) % 370
        d.line((x - 10 * w, y, x + 10 * w, y), fill="#9bcbd0", width=2)
    pill(d, 33, 55, "THE VERDICT")
    title(d, "Ice on top.\nOcean below.")
    return image


SHOTS = (coast, overhead, cutaway, depth, shipping, finale)
CUES = ("impact", "chime", "water", "whoosh", "impact", "chime")


def picture(directory, timeline, output):
    video = load_config()["video"]
    fps = timeline["fps"]
    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
               "-video_size", f"{W}x{H}", "-framerate", str(fps), "-i", "pipe:0", "-c:v",
               "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
               "-threads", str(video["threads"]), str(output)]
    scenes = timeline["scenes"]
    starts = [scene["start_frame"] for scene in scenes]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for frame in range(1, timeline["frame_count"] + 1):
            index = bisect.bisect_right(starts, frame) - 1
            scene = scenes[index]
            progress = (frame - scene["start_frame"]) / max(1, scene["end_frame"] - scene["start_frame"])
            image = SHOTS[index](progress, (frame - 1) / fps)
            if frame == 1:
                image.save(directory / "poster.png")
            encoder.stdin.write(image.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg could not encode the picture track")


def main():
    directory = ROOT / "storage/pacific-ice"
    output = ROOT / "outputs/pacific-ice"
    output.mkdir(exist_ok=True)
    cfg = load_config()["video"]
    timing = read_json(directory / "word_timestamps.json")
    script = read_json(directory / "script.json")
    timeline = build_timeline(script, timing, cfg["fps"], [W, H])
    for scene, cue in zip(timeline["scenes"], CUES, strict=True):
        cue_time = scene["start"] + min(.38, (scene["end"] - scene["start"]) * .35)
        scene["sound_cues"] = [{"time": cue_time, "kind": cue}]
    track = directory / "picture.mp4"
    with production_lock():
        write_json(directory / "timeline.json", timeline)
        picture(directory, timeline, track)
        path = output / "stickforge.mp4"
        report = assemble(directory, timeline, timing, cfg["threads"], cfg["font"], path, picture_track=track)
        report.update(voice="aura-2-arcas-en", speech_pace=1.0, animated_scenes=len(SHOTS),
                      estimated_deepgram_usd=timing["estimated_total_usd"])
        write_json(path.with_suffix(".qa.json"), report)
        (output / "thumbnail.png").write_bytes((directory / "poster.png").read_bytes())
        print(path, report, flush=True)


if __name__ == "__main__":
    main()
