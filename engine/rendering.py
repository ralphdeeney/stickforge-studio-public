import hashlib
import json
import re
import shutil
import stat
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from PIL import Image

from .core import ROOT, Blocked, atomic, check_space, run, write_json

BLENDER_VERSION = "4.5.17"
FRAME = re.compile(r"frame-(\d{6})\.png")
ASSET = re.compile(r"assets/milo-[a-z]+-[a-z]+-(rest|talk|blink)\.png")


def blender_path():
    local = ROOT / ".tools" / f"blender-{BLENDER_VERSION}-linux-x64" / "blender"
    return str(local) if local.is_file() else shutil.which("blender")


def frame_name(index):
    return f"frame-{index:06}.png"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def artifact_id(directory):
    files = [directory / "timeline.json", ROOT / "engine/blender_scene.py"]
    files.extend(sorted(path for path in (directory / "assets").glob("*.png")
                        if ASSET.fullmatch(f"assets/{path.name}")))
    return sha("".join(sha(path.read_bytes()) for path in files).encode())


def image_hash(path, size):
    with Image.open(path) as image:
        if image.size != tuple(size) or image.format != "PNG":
            raise ValueError(f"Invalid frame size or format in {path.name}")
        image.verify()
    with Image.open(path) as image:
        image.load()
    return sha(path.read_bytes())


def missing_frames(directory, size, count, hashes):
    missing = []
    for index in range(1, count + 1):
        name = frame_name(index)
        try:
            if name in hashes and image_hash(directory / name, size) == hashes[name]:
                continue
        except (OSError, SyntaxError, ValueError):
            pass
        missing.append(index)
    return missing


def create_package(directory, timeline, job, target, max_bytes):
    members = {"timeline.json": (directory / "timeline.json").read_bytes(),
               "blender_scene.py": (ROOT / "engine/blender_scene.py").read_bytes()}
    required = {f"assets/milo-{shot['expression']}-{shot.get('pose', 'standing')}-{state}.png"
                for shot in timeline["scenes"] for state in ("rest", "talk", "blink")}
    for name in sorted(required):
        if ASSET.fullmatch(name) is None:
            raise ValueError("Unexpected texture name")
        members[name] = (directory / name).read_bytes()
    manifest = {"job": job, "version": "0.1.0", "blender": BLENDER_VERSION,
                "frames": [1, timeline["frame_count"]], "size": timeline["size"], "fps": timeline["fps"],
                "renderers": {"eevee": "NVIDIA", "cycles": ["CUDA", "OPTIX"]},
                "expected_outputs": "frame-%06d.png", "inputs": {name: sha(data) for name, data in members.items()}}
    members["manifest.json"] = json.dumps(manifest, sort_keys=True).encode()
    if sum(map(len, members.values())) > max_bytes:
        raise ValueError("Render package exceeds maximum size")
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        archive = Path(scratch) / "package.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
            for name, data in members.items():
                output.writestr(name, data)
        if archive.stat().st_size > max_bytes:
            raise ValueError("Compressed render package exceeds maximum size")
        archive.replace(target)
    return manifest


def import_batch(archive, directory, indices, size, expected=None):
    names = {frame_name(index) for index in indices}
    expected_names = names | {"batch.json"}
    max_bytes = len(names) * (size[0] * size[1] * 4 + 1_000_000) + 65_536
    directory.mkdir(parents=True, exist_ok=True)
    check_space(directory, max_bytes * 2)
    with zipfile.ZipFile(archive) as source, tempfile.TemporaryDirectory(dir=directory) as scratch:
        infos = source.infolist()
        if (len(infos) != len(expected_names) or {item.filename for item in infos} != expected_names
                or sum(item.file_size for item in infos) > max_bytes):
            raise ValueError("Unsafe or unexpected batch archive layout")
        for item in infos:
            mode = stat.S_IFMT(item.external_attr >> 16)
            if mode not in (0, stat.S_IFREG) or item.flag_bits & 1:
                raise ValueError("Batch archive includes a non-regular or encrypted member")
        if source.getinfo("batch.json").file_size > 65_536:
            raise ValueError("Batch manifest exceeds its limit")
        manifest = json.loads(source.read("batch.json"))
        if expected and any(manifest.get(key) != value for key, value in expected.items()):
            raise ValueError("Batch metadata does not match the approved render package")
        if set(manifest["sha256"]) != names:
            raise ValueError("Batch manifest frame list is wrong")
        paths = {}
        for name in sorted(names):
            path = Path(scratch) / name
            with source.open(name) as reader, path.open("wb") as writer:
                shutil.copyfileobj(reader, writer)
            if image_hash(path, size) != manifest["sha256"][name]:
                raise ValueError(f"Wrong checksum for {name}")
            paths[name] = path
        for name, path in paths.items():
            path.replace(directory / name)
    return manifest


def local_render(directory, frames, output, threads, samples=4):
    blender = blender_path()
    if not blender:
        raise Blocked("Pinned Blender is required for local previews")
    output.mkdir(parents=True, exist_ok=True)
    log = output / "blender.log"
    with log.open("ab") as handle:
        run(blender, "-b", "-t", threads, "--python-exit-code", 1, "--python", ROOT / "engine/blender_scene.py",
            "--", "--input", directory.resolve(), "--output", output.resolve(), "--frames",
            ",".join(map(str, frames)), "--threads", threads, "--samples", samples,
            stdout=handle, stderr=subprocess.STDOUT, timeout=900)


class Colab:
    def __init__(self, config, session, executable="colab"):
        if config["auth"] not in ("adc", "oauth2"):
            raise ValueError("Unsupported Colab auth mode")
        self.config = config
        self.base = [executable, f"--auth={config['auth']}"]
        self.session = session
        self.deadline = time.monotonic() + config["max_runtime_seconds"]

    def call(self, command, *args, session=True, retry=False, input=None):
        argv = [*self.base, command, *(["-s", self.session] if session else []), *args]
        attempts = self.config["transfer_retries"] + 1 if retry else 1
        for attempt in range(attempts):
            remaining = self.deadline - time.monotonic()
            if remaining <= 0 and command != "stop":
                raise Blocked("Colab runtime time budget reached")
            try:
                result = run(*argv, text=True, capture_output=True, input=input,
                             **({"stdin": subprocess.DEVNULL} if input is None else {}),
                             timeout=60 if command == "stop" else min(remaining, 240))
                return result.stdout
            except subprocess.CalledProcessError as exc:
                reason = (exc.stderr or "") + (exc.stdout or "")
                if any(word in reason.lower() for word in ("credential", "unauthenticated", "oauth", "403", "401")):
                    raise Blocked(f"Colab {command} requires valid Google authorization") from None
                if command == "new" or attempt + 1 == attempts:
                    raise Blocked(f"Colab {command} failed with exit code {exc.returncode}. "
                                  "Check eligibility, quota, or session logs.") from None
            except subprocess.TimeoutExpired:
                if attempt + 1 == attempts:
                    raise Blocked(f"Colab {command} timed out") from None
            time.sleep(min(2 ** attempt, max(0, self.deadline - time.monotonic())))

    def usage(self):
        return self.call("usage", session=False)

    def sessions(self):
        return self.call("sessions", session=False)

    def create(self):
        return self.call("new", "--gpu", "T4")

    def status(self):
        return self.call("status")

    def execute(self, script):
        return self.call("exec", "--timeout", "180", input=script)

    def install(self, *packages):
        return self.call("install", *packages)

    def upload(self, local, remote):
        return self.call("upload", str(local), remote, retry=True)

    def download(self, remote, local):
        return self.call("download", remote, str(local), retry=True)

    def logs(self):
        return self.call("log", "-n", "20")

    def stop(self):
        return self.call("stop")


def preflight(client, cfg):
    usage = client.usage()
    balance = re.search(r"Current balance:\s*([0-9.]+)", usage)
    projected = cfg["approved_t4_units_per_hour"] * cfg["max_runtime_seconds"] / 3600
    if cfg["max_compute_units"] <= 0 or projected <= 0:
        raise Blocked("Set the approved T4 hourly rate and compute-unit cap in the project configuration")
    if not balance or projected > min(float(balance[1]), cfg["max_compute_units"]):
        raise Blocked("Estimated T4 usage exceeds the approved cap or available balance")
    return {"usage_before": usage.strip(), "projected_units": projected}


def session_exists(stdout, name):
    return re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", stdout) is not None


def bind_render(directory, engine, backend, samples, *, persist=True):
    path = directory / "render-settings.json"
    binding = {"assets": artifact_id(directory), "engine": engine, "backend": backend, "samples": samples}
    if path.exists() and json.loads(path.read_text()) != binding:
        raise ValueError("Render settings changed after checkpointing. Create a new job for changed inputs.")
    if persist:
        write_json(path, binding)
    return binding


def render_remote(store, job, directory, timeline, cfg, *, engine="cycles", backend="CUDA", benchmark=False):
    if engine not in ("eevee", "cycles") or backend not in ("CUDA", "OPTIX"):
        raise ValueError("Invalid renderer")
    name = f"stickforge-{'benchmark-' if benchmark else ''}{job}"
    remote = f"/content/{name}"
    client = Colab(cfg, name)
    samples = 4 if benchmark else 24
    binding = bind_render(directory, engine, backend, samples, persist=False)
    frame_dir = directory / "frames"
    pending = missing_frames(frame_dir, timeline["size"], timeline["frame_count"], store.hashes(job))
    cleanup = directory / "runtime-cleanup.txt"
    if not pending:
        if cleanup.exists():
            client.stop()
            cleanup.unlink()
        return
    check_space(directory, timeline["size"][0] * timeline["size"][1] * 3 * len(pending))
    package = directory / "render.zip"
    manifest = create_package(directory, timeline, job, package, cfg["max_package_bytes"])
    usage = preflight(client, cfg)
    bind_render(directory, engine, backend, samples)
    write_json(directory / "compute-preflight.json", usage)
    existing = client.sessions()
    active_error = None
    try:
        if not session_exists(existing, name):
            client.create()
        atomic(directory / "remote-status.txt", client.status().encode())
        client.execute(f"from pathlib import Path\nPath({remote!r}).mkdir(exist_ok=True)")
        client.upload(package, remote + "/input.zip")
        worker = (ROOT / "workers/colab/render_worker.py").read_text()
        setup_log = client.execute(worker + f"\nprepare(Path({remote!r}), {manifest['inputs']!r})")
        atomic(directory / "remote-setup.log", setup_log.encode())
        for offset in range(0, len(pending), cfg["batch_frames"]):
            indices = pending[offset:offset + cfg["batch_frames"]]
            output = client.execute(
                f"render_batch(Path({remote!r}), {indices!r}, {engine!r}, {backend!r}, {binding['samples']})"
            )
            with (directory / "remote-render.log").open("a") as log:
                log.write(output)
            with tempfile.TemporaryDirectory(dir=directory) as scratch:
                batch = Path(scratch) / "batch.zip"
                client.download(remote + "/batch.zip", batch)
                report = import_batch(batch, frame_dir, indices, timeline["size"], expected={
                    "job": job, "inputs": manifest["inputs"], "engine": engine, "backend": backend,
                    "samples": binding["samples"], "renderer_kind": "gpu",
                })
                store.batch(job, indices[0], indices[-1], report["sha256"])
                write_json(directory / f"batch-{indices[0]:06}.json", report)
    except BaseException as exc:
        active_error = exc
        try:
            atomic(directory / "remote-session.log", client.logs().encode())
        except (Blocked, OSError):
            pass
        raise
    finally:
        try:
            client.stop()
            (directory / "runtime-cleanup.txt").unlink(missing_ok=True)
        except Blocked as exc:
            atomic(directory / "runtime-cleanup.txt", f"{name}: {exc}\n".encode())
            if active_error is None:
                raise
