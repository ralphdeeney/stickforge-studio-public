import io
import math
import struct
import wave

from engine.audio import alignment, fingerprint, narration
from engine.characters import character_assets
from engine.core import ROOT, atomic, read_json, write_json
from engine.story import build_timeline


def fixture(directory, fps, size):
    directory.mkdir(parents=True, exist_ok=True)
    script = read_json(ROOT / "examples/smoke.json")
    write_json(directory / "script.json", script)
    text = narration(script)
    spans = [(0.34, .62), (.65, .92), (.94, 1.12), (1.14, 1.66),
             (2.13, 2.28), (2.32, 2.66), (2.76, 3.05), (3.17, 3.32), (3.39, 3.75), (3.81, 4.29)]
    words = [{"word": token.strip(",.!").lower(), "punctuated_word": token,
              "start": start, "end": end, "confidence": 1.0}
             for token, (start, end) in zip(text.split(), spans, strict=True)]
    rate, duration = 48000, 5.0
    buffer = io.BytesIO()
    samples = bytearray()
    for index in range(int(duration * rate)):
        seconds = index / rate
        swell = math.sin(math.pi * seconds / duration) ** 2
        value = (math.sin(2 * math.pi * 130.81 * seconds) + 0.45 * math.sin(2 * math.pi * 196 * seconds))
        samples.extend(struct.pack("<h", int(310 * swell * value)))
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(samples)
    atomic(directory / "narration.wav", buffer.getvalue())
    timing = {"source": "synthetic captions and tonal bed, no speech", "duration": duration, "words": words,
              "alignment": alignment(text, words), "script_id": fingerprint(script)}
    write_json(directory / "word_timestamps.json", timing)
    timeline = build_timeline(script, timing, fps, size)
    write_json(directory / "timeline.json", timeline)
    character_assets(directory / "assets", timeline["scenes"])
    return timing, timeline
