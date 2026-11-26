import hashlib
import json
import shutil
import stat
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path

VERSION = "4.5.17"
ARCHIVE = f"blender-{VERSION}-linux-x64.tar.xz"
CHECKSUM = "b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(root, expected=None):
    with zipfile.ZipFile(root / "input.zip") as package:
        infos = package.infolist()
        names = {info.filename for info in infos}
        if (len(names) != len(infos) or sum(info.file_size for info in infos) > 25_000_000
                or "manifest.json" not in names):
            raise ValueError("Invalid render package")
        for info in infos:
            path = Path(info.filename)
            if (path.is_absolute() or ".." in path.parts or "\\" in info.filename
                    or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
                    or info.flag_bits & 1):
                raise ValueError("Unsafe render package entry")
        manifest = json.loads(package.read("manifest.json"))
        if manifest["blender"] != VERSION or names != set(manifest["inputs"]) | {"manifest.json"}:
            raise ValueError("Render package manifest mismatch")
        if expected is not None and expected != manifest["inputs"]:
            raise ValueError("Render package does not match submitted checksums")
        import re
        for name, checksum in manifest["inputs"].items():
            if name not in {"blender_scene.py", "roman_world.py", "timeline.json"} and not re.fullmatch(
                    r"assets/milo-[a-z]+-[a-z]+-(rest|talk|blink)\.png", name):
                raise ValueError("Unexpected render package file")
            data = package.read(name)
            if sha(data) != checksum:
                raise ValueError("Render package checksum mismatch")
            path = root / "input" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    blender = root / ARCHIVE.removesuffix(".tar.xz") / "blender"
    if not blender.is_file():
        path = root / ARCHIVE
        url = f"https://download.blender.org/release/Blender4.5/{ARCHIVE}"
        with urllib.request.urlopen(url, timeout=60) as response, path.open("wb") as output:
            shutil.copyfileobj(response, output)
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != CHECKSUM:
                raise ValueError("Blender release checksum mismatch")
        subprocess.run(["tar", "-xJf", path, "-C", root], check=True, timeout=180)
        path.unlink()
    version = subprocess.check_output([blender, "--version"], text=True, timeout=20)
    print(version.splitlines()[0], flush=True)
    hardware = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv"],
        text=True, timeout=20,
    )
    print(hardware.strip(), flush=True)


def render_batch(root, frames, engine="cycles", backend="CUDA", samples=24):
    if not frames or len(frames) > 48 or any(type(frame) is not int or frame < 1 for frame in frames):
        raise ValueError("Invalid GPU batch frame list")
    output = root / "frames"
    output.mkdir(exist_ok=True)
    blender = root / ARCHIVE.removesuffix(".tar.xz") / "blender"
    log = root / "gpu-samples.csv"
    graphics_flags = ["--debug-gpu"] if engine == "eevee" else []
    start = time.monotonic()
    with log.open("w") as data:
        monitor = subprocess.Popen(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu,driver_version",
             "--format=csv", "-lms", "200"], stdout=data)
        try:
            result = subprocess.run([blender, "-b", "-t", "2", *graphics_flags, "--python-exit-code", "1",
                            "--python", root / "input/blender_scene.py", "--", "--gpu", "--engine", engine,
                            "--backend", backend, "--samples", str(samples), "--input", root / "input",
                            "--output", output, "--frames", ",".join(map(str, frames))],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=220)
            (root / "blender-render.log").write_text(result.stdout)
            if result.returncode:
                raise RuntimeError(f"Blender {engine} exited with code {result.returncode}\n"
                                   f"{result.stdout[-5000:]}")
            if engine == "eevee" and any(
                    name in result.stdout.lower() for name in ("llvmpipe", "softpipe", "software rasterizer")):
                raise RuntimeError("EEVEE selected a software graphics device")
            for line in result.stdout.splitlines():
                if "GPU devices:" in line or "graphics renderer:" in line:
                    print(line, flush=True)
        finally:
            monitor.terminate()
            monitor.wait(timeout=10)
    sample_lines = log.read_text().splitlines()
    utilization = []
    for line in sample_lines[1:]:
        row = line.split(",")
        if len(row) >= 5 and row[3].strip().split()[0].isdigit():
            utilization.append(int(row[3].strip().split()[0]))
    if not utilization or max(utilization) == 0:
        raise RuntimeError("GPU utilization was not observed during render")
    with zipfile.ZipFile(root / "input.zip") as inputs:
        identity = json.loads(inputs.read("manifest.json"))
    paths = [output / f"frame-{frame:06}.png" for frame in frames]
    elapsed = time.monotonic() - start
    manifest = {"job": identity["job"], "inputs": identity["inputs"], "renderer_kind": "gpu",
                "sha256": {path.name: sha(path.read_bytes()) for path in paths},
                "bytes": {path.name: path.stat().st_size for path in paths},
                "engine": engine, "backend": backend, "samples": samples, "elapsed_seconds": elapsed,
                "seconds_per_frame": elapsed / len(paths), "peak_gpu_utilization_percent": max(utilization),
                "gpu_samples": sample_lines}
    if elapsed > 220:
        raise RuntimeError("Batch exceeded runtime limit")
    with zipfile.ZipFile(root / "batch.zip", "w", compression=zipfile.ZIP_STORED) as batch:
        for path in paths:
            batch.write(path, path.name)
        batch.writestr("batch.json", json.dumps(manifest))
