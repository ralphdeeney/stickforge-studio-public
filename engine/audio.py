import hashlib
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
import wave
from difflib import SequenceMatcher
from io import BytesIO

from .core import ROOT, Blocked, atomic, read_json, run, secret, write_json


def wav_duration(data):
    with wave.open(BytesIO(data)) as wav:
        if wav.getnframes() <= 0 or wav.getframerate() <= 0:
            raise ValueError("Empty WAV audio")
        return wav.getnframes() / wav.getframerate()


def narration(script):
    return " ".join(scene["narration"].strip() for scene in script["scenes"])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(*parts):
    return digest(json.dumps(parts, sort_keys=True).encode())


def estimate(text, seconds, cfg):
    return len(text) * cfg["tts_per_character_usd"] + seconds / 60 * cfg["stt_per_minute_usd"]


def request(endpoint, params, content_type, body, key):
    url = f"https://api.deepgram.com/v1/{endpoint}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, body, {"Authorization": f"Token {key}", "Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            data = response.read(32 * 1024 * 1024 + 1)
            if len(data) > 32 * 1024 * 1024:
                raise ValueError("Deepgram response exceeded 32 MiB")
            return data
    except urllib.error.HTTPError as exc:
        raise Blocked(f"Deepgram {endpoint} returned HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise Blocked(f"Deepgram {endpoint} connection failed") from exc


def tokens(value):
    return re.findall(r"[^\W_]+(?:[’'][^\W_]+)*", value.casefold().replace("’", "'"))


def alignment(text, words):
    intended = tokens(text)
    heard = [tokens(word["word"]) for word in words]
    flat = [token for item in heard for token in item]
    owners = [index for index, item in enumerate(heard) for _ in item]
    matcher = SequenceMatcher(a=intended, b=flat, autojunk=False)
    return {
        "differences": [{"kind": kind, "script": intended[a:b], "transcript": flat[c:d]}
                        for kind, a, b, c, d in matcher.get_opcodes() if kind != "equal"],
        "low_confidence": [word for word in words if word["confidence"] < 0.8],
        "script_to_word": {str(a + offset): owners[b + offset]
                           for a, b, size in matcher.get_matching_blocks() for offset in range(size)},
    }


def parse_words(response, seconds):
    result = response["results"]["channels"][0]["alternatives"][0]
    words = []
    previous_end = 0.0
    for entry in result["words"]:
        start, end, confidence = (float(entry[k]) for k in ("start", "end", "confidence"))
        word = entry["word"]
        punctuated = entry.get("punctuated_word", word)
        if (not isinstance(word, str) or not word.strip() or not isinstance(punctuated, str)
                or not all(map(math.isfinite, (start, end, confidence)))
                or not (0 <= previous_end <= start < min(end, seconds) and end <= seconds + 0.001)
                or not 0 <= confidence <= 1):
            raise ValueError("Invalid or out-of-order word timestamp")
        words.append(dict(word=word, punctuated_word=punctuated, start=start,
                          end=min(end, seconds), confidence=confidence))
        previous_end = end
    if not words:
        raise ValueError("Deepgram returned no timestamped words")
    return words


def process_wav(source, target, pace, threads):
    temporary = target.with_suffix(".partial.wav")
    try:
        run("ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", threads, "-filter_threads", threads,
            "-i", source, "-af",
            f"atempo={pace},loudnorm=I=-16:TP=-2:LRA=8,alimiter=limit=0.8:level=false",
            "-ar", 48000, "-ac", 1, "-c:a", "pcm_s16le", temporary)
        wav_duration(temporary.read_bytes())
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def voice(job_dir, script, cfg, threads, duration, cache=ROOT / "storage/audio"):
    text = narration(script)
    if len(text) > 2000:
        raise ValueError("This narration exceeds the single-request 2,000-character limit")
    tts = {"model": cfg["voice"], "encoding": "linear16", "container": "wav", "sample_rate": 48000}
    stt = {"model": cfg["stt_model"], "punctuate": "true", "language": "en"}
    source = cache / (fingerprint(text, tts) + ".wav")
    key = secret("DEEPGRAM_API_KEY")
    requests_this_run = []
    if not source.exists():
        projected = estimate(text, duration * 2, cfg)
        if projected > cfg["budget_usd"] or cfg["budget_usd"] <= 0:
            raise Blocked(f"Estimated Deepgram cost is ${projected:.5f}. Set an approved budget first")
        if not key:
            raise Blocked("DEEPGRAM_API_KEY is required")
        data = request("speak", tts, "application/json", json.dumps({"text": text}).encode(), key)
        wav_duration(data)
        atomic(source, data)
        requests_this_run.append("speak")
    job_dir.mkdir(parents=True, exist_ok=True)
    final = job_dir / "narration.wav"
    processed = cache / (fingerprint(digest(source.read_bytes()), cfg["pace"], "loudnorm-v1") + ".wav")
    if not processed.exists():
        process_wav(source, processed, cfg["pace"], threads)
    data = processed.read_bytes()
    seconds = wav_duration(data)
    response_path = cache / (fingerprint(digest(data), stt) + ".json")
    if not response_path.exists():
        if estimate(text, seconds, cfg) > cfg["budget_usd"] or cfg["budget_usd"] <= 0:
            raise Blocked("Actual narration duration exceeds the approved speech budget")
        if not key:
            raise Blocked("DEEPGRAM_API_KEY is required")
        response = json.loads(request("listen", stt, "audio/wav", data, key))
        parse_words(response, seconds)
        write_json(response_path, response)
        requests_this_run.append("listen")
    words = parse_words(read_json(response_path), seconds)
    atomic(final, data)
    report = {
        "source": "deepgram", "duration": seconds, "words": words,
        "alignment": alignment(text, words), "estimated_total_usd": estimate(text, seconds, cfg),
        "tts_cache": source.name, "stt_cache": response_path.name,
        "requests_this_run": requests_this_run,
        "script_id": fingerprint(script),
    }
    write_json(job_dir / "word_timestamps.json", report)
    return report
