"""Serve the StickForge dashboard on the Instabox desktop."""

import argparse
import json
import logging
import mimetypes
import re
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from dashboard.render import STYLES, VOICES, cost_bound, render_preview, script_from_text
from engine.audio import narration
from engine.core import ROOT, Blocked, load_config, read_json, run, write_json


HERE = ROOT / "dashboard"
RUNS = ROOT / "storage" / "dashboard"
ACTIVE = threading.Lock()
DRAFT_ACTIVE = threading.Lock()
SAMPLES = (
    ("pacific-ice", "pacific-ice", "What if the Pacific froze?", "aura-2-arcas-en"),
    ("roman-arcas", "0da84d38ddfa-arcas", "How Roman concrete heals", "aura-2-arcas-en"),
    ("roman", "0da84d38ddfa", "How Roman concrete heals", "aura-2-thalia-en"),
)
DRAFT_SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}, "paragraphs": {"type": "array", "items": {"type": "string"}}},
    "required": ["title", "paragraphs"],
    "additionalProperties": False,
}


def draft(topic, duration, tone):
    prompt = (
        f"Write a voiceover for a {duration}-second vertical video. Tone: {tone}. "
        f"Use about {round(duration * 2.25)} words in 5 or 6 short paragraphs, one beat per paragraph. "
        "Open with a specific hook, develop a clear explanation or story, and close with a payoff. "
        "Write only the words to be spoken in the paragraphs. Use plain English and omit headings, "
        "directions, and citations from the voiceover. Avoid unsupported precise claims. "
        "Return a short title and the paragraphs in the given JSON schema. Use no tools. "
        f"Topic: {json.dumps(topic)}"
    )
    with tempfile.TemporaryDirectory(prefix="stickforge-draft-") as scratch:
        path = Path(scratch)
        schema, result = path / "response.json", path / "draft.json"
        write_json(schema, DRAFT_SCHEMA)
        try:
            run("codex", "exec", "--ephemeral", "--ignore-user-config", "--sandbox", "read-only",
                "--disable", "shell_tool", "--disable", "hooks", "--disable", "multi_agent",
                "-c", 'approval_policy="never"', "-c", 'web_search="disabled"',
                "--skip-git-repo-check", "--output-schema", schema, "-o", result, "-",
                cwd=path, input=prompt, capture_output=True, text=True, timeout=110)
        except (OSError, subprocess.SubprocessError) as exc:
            raise Blocked("Codex drafting is unavailable. You can still write or paste a script.") from exc
        response = read_json(result)
    return {"title": response["title"], "script": "\n\n".join(response["paragraphs"])}


def start_render(payload):
    script = script_from_text(payload["title"], payload["script"], payload["style"])
    if len(narration(script)) > 2000:
        raise ValueError("Keep the script within 2,000 characters.")
    payload["estimate"] = cost_bound(script, payload["duration"])
    if payload["narrated"] and (not payload.get("credit_approved") or payload["estimate"] > 0.08):
        raise ValueError("Approve up to $0.08 of existing Deepgram free credits to use narration.")
    if not ACTIVE.acquire(blocking=False):
        raise Blocked("A dashboard render is already running. Wait for it to finish.")
    job_id = uuid.uuid4().hex
    directory = RUNS / job_id
    try:
        directory.mkdir(parents=True, mode=0o700)
        record = {key: payload[key] for key in ("title", "duration", "voice", "narrated")}
        record.update(id=job_id, state="running", message="Preparing storyboard")
        write_json(directory / "status.json", record)
        threading.Thread(target=process_render, args=(directory, payload, record), daemon=True).start()
    except BaseException:
        ACTIVE.release()
        raise
    return record


def process_render(directory, payload, record):
    status = directory / "status.json"

    def progress(message):
        record["message"] = message
        write_json(status, record)

    try:
        report = render_preview(directory, payload, progress)
        base = f"/runs/{directory.name}"
        record.update(state="complete", duration=report["duration"], message="Preview ready", video=f"{base}/preview.mp4",
                      poster=f"{base}/poster.png", qa=report)
    except (ValueError, Blocked) as exc:
        record.update(state="failed", message=str(exc))
    except Exception:
        logging.exception("Storyboard render failed")
        record.update(state="failed", message="The preview could not render. Check the local dashboard log.")
    finally:
        try:
            write_json(status, record)
        finally:
            ACTIVE.release()


def voice_options():
    default = load_config()["audio"]["voice"]
    voices = dict(VOICES)
    voices.setdefault(default, default)
    return voices, default


def library():
    completed = []
    for path in sorted(RUNS.glob("*/status.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        record = read_json(path)
        if record["state"] == "complete":
            completed.append(record)
        if len(completed) == 8:
            break
    for key, job, title, voice in SAMPLES:
        directory = ROOT / "outputs" / job
        report = directory / "stickforge.qa.json"
        if report.is_file():
            completed.append({"id": key, "title": title, "duration": read_json(report)["duration"],
                              "state": "complete", "narrated": True, "full_render": True, "voice": voice,
                              "video": f"/sample/{key}/stickforge.mp4", "poster": f"/sample/{key}/thumbnail.png"})
    return completed


class Dashboard(BaseHTTPRequestHandler):
    def json_reply(self, value, status=HTTPStatus.OK):
        data = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(data))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def request_origin(self):
        host = self.headers.get("Host")
        if host in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
            return f"http://{host}"
        if host == self.server.cloudflare_host and self.headers.get("Cf-Access-Jwt-Assertion"):
            # The loopback-only Cloudflare Tunnel ingress validates this assertion before forwarding.
            return f"https://{host}"
        return None

    def do_POST(self):
        origin = self.request_origin()
        if origin is None or self.headers.get("Origin") != origin:
            return self.json_reply({"error": "Open the dashboard on its local address."}, HTTPStatus.FORBIDDEN)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 16000 or self.headers.get_content_type() != "application/json":
                raise ValueError("Send a small JSON request.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict) or type(body.get("duration")) is not int or not 45 <= body["duration"] <= 60:
                raise ValueError("Choose a duration from 45 to 60 seconds.")
            if self.path == "/api/draft":
                topic, tone = body.get("topic", ""), body.get("tone")
                if not isinstance(topic, str) or not 1 <= len(topic.strip()) <= 500:
                    raise ValueError("Enter a topic in 500 characters or fewer.")
                if tone not in ("Curious", "Cinematic", "Playful"):
                    raise ValueError("Choose a writing tone.")
                if not DRAFT_ACTIVE.acquire(blocking=False):
                    raise Blocked("A draft is already being generated.")
                try:
                    return self.json_reply(draft(topic.strip(), body["duration"], tone))
                finally:
                    DRAFT_ACTIVE.release()
            if self.path == "/api/render":
                body.setdefault("pace", "natural")
                if (not isinstance(body.get("title"), str) or not 1 <= len(body["title"].strip()) <= 120
                        or not isinstance(body.get("script"), str) or not body["script"].strip()
                        or body.get("voice") not in voice_options()[0] or body.get("style") not in STYLES
                        or body["pace"] not in ("natural", "fit")
                        or type(body.get("narrated")) is not bool or type(body.get("credit_approved")) is not bool):
                    raise ValueError("Enter a title and script, then choose a set and voice.")
                return self.json_reply(start_render(body), HTTPStatus.ACCEPTED)
            return self.json_reply({"error": "Route not found."}, HTTPStatus.NOT_FOUND)
        except (ValueError, TypeError) as exc:
            return self.json_reply({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Blocked as exc:
            return self.json_reply({"error": str(exc)}, HTTPStatus.CONFLICT)

    def do_GET(self):
        if self.request_origin() is None:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        path = urlsplit(self.path).path
        if path == "/api/library":
            voices, default = voice_options()
            return self.json_reply({"outputs": library(), "voices": voices, "default_voice": default})
        status = re.fullmatch(r"/api/render/([0-9a-f]{32})", path)
        if status:
            file = RUNS / status[1] / "status.json"
            if file.is_file():
                state = read_json(file)
                if state["state"] == "running" and not ACTIVE.locked():
                    state.update(state="failed", message="The dashboard restarted before this preview finished.")
                return self.json_reply(state)
        files = {"/": HERE / "index.html", "/app.js": HERE / "app.js", "/style.css": HERE / "style.css"}
        for key, job, _, _ in SAMPLES:
            for name in ("stickforge.mp4", "thumbnail.png"):
                files[f"/sample/{key}/{name}"] = ROOT / "outputs" / job / name
        media = re.fullmatch(r"/runs/([0-9a-f]{32})/(preview\.mp4|poster\.png)", path)
        file = RUNS / media[1] / media[2] if media else files.get(path)
        if not file or not file.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.send_file(file)

    def send_file(self, file):
        size = file.stat().st_size
        start, end = 0, size - 1
        header = self.headers.get("Range")
        if header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
            if not match or (not match[1] and not match[2]):
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
            start = int(match[1]) if match[1] else max(0, size - int(match[2]))
            end = min(end, int(match[2])) if match[1] and match[2] else end
            if start > end:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
        self.send_response(HTTPStatus.PARTIAL_CONTENT if header else HTTPStatus.OK)
        if header:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Type", mimetypes.guess_type(file)[0] or "application/octet-stream")
        self.send_header("Content-Length", end - start + 1)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with file.open("rb") as source:
            source.seek(start)
            remaining = end - start + 1
            try:
                while remaining and (chunk := source.read(min(remaining, 65536))):
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--cloudflare-host",
                        help="Public hostname handled by an Access-validating Cloudflare Tunnel ingress")
    args = parser.parse_args()
    if args.cloudflare_host and not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", args.cloudflare_host):
        parser.error("--cloudflare-host must be a DNS hostname")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Dashboard) as server:
        server.cloudflare_host = args.cloudflare_host
        print(f"StickForge Studio · http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
