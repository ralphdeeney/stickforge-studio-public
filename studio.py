import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from engine.audio import estimate, fingerprint, narration, voice
from engine.characters import character_assets
from engine.core import ROOT, Blocked, Store, load_config, production_lock, read_json, run, secret, write_json
from engine.benchmark import benchmark_scene
from engine.post import assemble, contact_sheet, shot_review, validate_video
from engine.rendering import (Colab, artifact_id, blender_path, create_package,
                              local_render, missing_frames, render_remote, render_free,
                              import_batch, bind_render)
from engine.story import build_timeline, validate_schema, validate_timeline


def print_json(value):
    print(json.dumps(value, indent=2))


def doctor(config):
    tools = {tool: shutil.which(tool) for tool in ("ffmpeg", "ffprobe", "node", "npm", "git", "colab", "codex")}
    tools["blender"] = blender_path()
    return {"tools": tools, "deepgram_key_present": bool(secret("DEEPGRAM_API_KEY")),
            "free_gib": round(shutil.disk_usage(ROOT).free / 2**30, 2),
            "cpu_count": os.cpu_count(), "fps": config["video"]["fps"]}


def options():
    parser = argparse.ArgumentParser(description="StickForge animation production studio")
    parser.add_argument("--config", type=Path, default=ROOT / "config/studio.toml")
    group = parser.add_subparsers(dest="command", required=True)
    for name in ("doctor", "setup", "list", "usage"):
        group.add_parser(name)
    cleanup = group.add_parser("cleanup", help="List or remove stale StickForge temporary output files")
    cleanup.add_argument("--apply", action="store_true")
    create = group.add_parser("create")
    create.add_argument("--topic", required=True)
    create.add_argument("--duration", type=int, choices=(5, 15, 30, 45, 60), required=True)
    for name in ("research", "script", "voice", "storyboard", "preview", "render", "resume",
                 "status", "export", "validate", "package", "approve", "cancel", "produce", "import-batch", "preview-video"):
        action = group.add_parser(name)
        action.add_argument("--job", required=True)
        if name in ("research", "script"):
            action.add_argument("--file", type=Path, required=True, help="Codex-authored script JSON")
        if name == "approve":
            action.add_argument("--stage", choices=("script", "voice", "character", "storyboard", "render"), required=True)
        if name == "voice":
            action.add_argument("--dry-run", action="store_true")
        if name == "storyboard":
            action.add_argument("--production", action="store_true")
        if name in ("render", "resume", "produce"):
            action.add_argument("--engine", choices=("eevee", "cycles"))
            action.add_argument("--backend", choices=("CUDA", "OPTIX"))
            action.add_argument("--free-t4", action="store_true",
                                help="Use the verified free-only T4 benchmark path")
            action.add_argument("--frame-limit", type=int, metavar="FRAMES",
                                help="Stop after this many verified frames and resume later")
        if name == "resume":
            action.add_argument("--recover-only", action="store_true",
                                help="Collect verified batches from a prior free runtime without starting a new one")
        if name == "import-batch":
            action.add_argument("--file", type=Path, required=True)
            action.add_argument("--frames", type=int, nargs="+", required=True)
        if name == "export":
            action.add_argument("--music", type=Path, help="Optional licensed music file")
    benchmark = group.add_parser("gpu-test")
    benchmark.add_argument("--engine", choices=("eevee", "cycles"), default="eevee")
    benchmark.add_argument("--backend", choices=("CUDA", "OPTIX"), default="CUDA")
    benchmark.add_argument("--frames", type=int, default=1)
    benchmark.add_argument("--prepare-only", action="store_true", help="Prepare an offline notebook package")
    benchmark.add_argument("--authorize", action="store_true",
                           help="Confirm account eligibility, authorized compute usage and the configured time limit")
    return parser.parse_args()


def approval_id(stage, directory, cfg):
    if stage == "script":
        return fingerprint(read_json(directory / "script.json"))
    if stage == "voice":
        return fingerprint(read_json(directory / "script.json"), {k: cfg["audio"][k]
                           for k in ("voice", "stt_model", "pace")})
    if stage == "character":
        return fingerprint((directory / "assets/milo-design-sheet.png").read_bytes().hex())
    return artifact_id(directory)


def preview_video(directory, timeline, timing, cfg):
    if timing["source"] != "deepgram":
        raise Blocked("Generate live Deepgram narration before rendering a preview video")
    duration = timeline["duration"]
    if duration > 8:
        raise Blocked("Local motion previews are limited to eight seconds. Use the still preview for longer jobs.")
    video = cfg["video"]
    path = directory / "motion-preview"
    path.mkdir(exist_ok=True)
    timeline = {**timeline, "size": video["preview_size"]}
    write_json(path / "timeline.json", timeline)
    for name in ("assets", "narration.wav"):
        link = path / name
        if not link.exists():
            link.symlink_to(directory / name, target_is_directory=name == "assets")
    local_render(path, range(1, timeline["frame_count"] + 1), path / "frames", video["threads"], samples=2)
    target = ROOT / "outputs" / directory.name / "preview.mp4"
    report = assemble(path, timeline, timing, video["threads"], video["font"], target)
    write_json(target.with_suffix(".qa.json"), {**report, "speech_source": timing["source"],
                                                "renderer": "Blender Cycles CPU preview"})
    print_json({"path": str(target), **report})


def benchmark(args, cfg, store):
    if not args.authorize and not args.prepare_only:
        raise Blocked("Verify your Colab plan and compute-unit budget before using --authorize")
    if not 1 <= args.frames <= cfg["colab"]["max_test_frames"]:
        raise ValueError("Frame count exceeds the configured benchmark limit")
    mark = store.create(f"GPU benchmark {args.engine}/{args.backend}", 5, 24)
    directory = store.path(mark)
    print(f"Benchmark job {mark}", flush=True)
    timeline = benchmark_scene(directory, 24, [180, 320])
    if args.frames < timeline["frame_count"]:
        duration = args.frames / timeline["fps"]
        timeline["scenes"] = [scene for scene in timeline["scenes"] if scene["start_frame"] <= args.frames]
        timeline.update(frame_count=args.frames, duration=duration)
        last = timeline["scenes"][-1]
        last.update(end_frame=args.frames, end=duration, words=[word for word in last["words"] if word["end"] <= duration])
        last["sound_cues"] = [cue for cue in last["sound_cues"] if cue["time"] < duration]
    validate_timeline(timeline)
    write_json(directory / "timeline.json", timeline)
    write_json(directory / "benchmark.json", {"engine": args.engine, "backend": args.backend, "frames": args.frames})
    if args.prepare_only:
        manifest = create_package(directory, timeline, mark, directory / "render.zip", cfg["colab"]["max_package_bytes"])
        notebook_settings(directory, manifest, vars(args), True)
        store.state(mark, "READY_TO_RENDER")
        print(directory / "render.zip")
        return
    store.state(mark, "RENDERING")
    try:
        render_remote(store, mark, directory, timeline, cfg["colab"], engine=args.engine,
                      backend=args.backend, benchmark=True)
    except (Blocked, OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        stage = "RENDER_INTERRUPTED" if (directory / "render-settings.json").exists() else "GPU_UNAVAILABLE"
        store.state(mark, stage, str(exc))
        raise
    store.state(mark, "RENDERED")


def job_action(args, cfg, store):
    job, command = args.job, args.command
    record, directory = store.get(job), store.path(job)
    if command == "status":
        print_json({**record, "directory": str(directory),
                    "checkpointed_frames": len(store.hashes(job)),
                    "artifacts": sorted(path.name for path in directory.glob("*"))})
        return
    if record["stage"] == "CANCELLED":
        raise ValueError("This job was cancelled")
    if command == "cancel":
        store.state(job, "CANCELLED")
        return
    if command in ("research", "script"):
        script = read_json(args.file)
        validate_schema("script", script)
        if (directory / "render-settings.json").exists():
            raise ValueError("Create a new job to revise a checkpointed render")
        write_json(directory / ("research.json" if command == "research" else "script.json"), script)
        store.state(job, "RESEARCHING" if command == "research" else "SCRIPT_READY")
        return
    if command == "approve":
        if args.stage in ("storyboard", "render") and not (directory / "contact-sheet.png").is_file():
            raise Blocked("Generate a contact sheet with the preview command before approval")
        if args.stage == "render":
            for stage in ("script", "voice", "character", "storyboard"):
                store.require(job, stage, approval_id(stage, directory, cfg))
        store.approve(job, args.stage, approval_id(args.stage, directory, cfg))
        if args.stage == "render":
            store.state(job, "READY_TO_RENDER")
        return
    script = read_json(directory / "script.json")
    validate_schema("script", script)
    threads = cfg["video"]["threads"]
    fps = record["fps"]
    if command in ("voice", "produce"):
        text = narration(script)
        if getattr(args, "dry_run", False):
            print_json({"characters": len(text), "voice": cfg["audio"]["voice"],
                        "estimated_usd": estimate(text, record["duration"] * 2, cfg["audio"]),
                        "budget_usd": cfg["audio"]["budget_usd"]})
            return
        for stage in ("script", "voice"):
            store.require(job, stage, approval_id(stage, directory, cfg))
        store.state(job, "VOICE_GENERATING")
        try:
            timing = voice(directory, script, cfg["audio"], threads, record["duration"])
        except Blocked as exc:
            store.state(job, "AWAITING_APPROVAL", str(exc))
            raise
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            store.state(job, "FAILED", str(exc))
            raise
        print_json({"duration": timing["duration"], "alignment": timing["alignment"]})
        store.state(job, "TIMESTAMPS_READY")
        if command == "voice":
            return
    else:
        timing_path = directory / "word_timestamps.json"
        timing = None if (directory / "benchmark.json").exists() else read_json(timing_path)
    if timing and timing["script_id"] != fingerprint(script):
        raise ValueError("Regenerate speech timings for this script")
    if command in ("storyboard", "produce"):
        existing = directory / "timeline.json"
        size = cfg["video"]["production_size"] if getattr(args, "production", False) else cfg["video"]["preview_size"]
        if command == "produce" and existing.exists():
            size = read_json(existing)["size"]
        timeline = build_timeline(script, timing, fps, size)
        if (directory / "render-settings.json").exists() and timeline != read_json(existing):
            raise ValueError("Create a new job to revise a checkpointed render")
        write_json(directory / "timeline.json", timeline)
        character_assets(directory / "assets", script["scenes"])
        store.state(job, "ASSETS_READY")
        if command == "storyboard":
            print(directory / "timeline.json")
            return
    else:
        timeline = read_json(directory / "timeline.json")
    validate_timeline(timeline)
    if command == "preview-video":
        if timing is None:
            raise Blocked("Motion previews require a narration job")
        preview_video(directory, timeline, timing, cfg)
        store.state(job, "PREVIEW_READY")
        return
    if command in ("preview", "produce"):
        if timeline["size"] == cfg["video"]["production_size"]:
            preview_dir = directory / "preview-input"
            preview_dir.mkdir(exist_ok=True)
            preview_timeline = {**timeline, "size": cfg["video"]["preview_size"]}
            write_json(preview_dir / "timeline.json", preview_timeline)
            if not (preview_dir / "assets").exists():
                (preview_dir / "assets").symlink_to(directory / "assets", target_is_directory=True)
        else:
            preview_dir = directory
        report = shot_review(timeline, artifact_id(directory))
        stills = {still["frame"]: directory / still["path"]
                  for shot in report["shots"] for still in shot["stills"].values()}
        selected = sorted(stills)
        local_render(preview_dir, selected, directory / "preview", threads)
        contact_sheet([stills[frame] for frame in selected], directory / "contact-sheet.png")
        write_json(directory / "shot-review.json", report)
        store.state(job, "PREVIEW_READY")
        if command == "preview":
            print(directory / "contact-sheet.png")
            return
    target = ROOT / "outputs" / job / "stickforge.mp4"
    if command == "import-batch":
        indices = sorted(set(args.frames))
        if len(indices) > 48 or indices[0] < 1 or indices[-1] > timeline["frame_count"]:
            raise ValueError("Invalid imported batch frame range")
        if not (directory / "benchmark.json").exists():
            for stage in ("script", "voice", "character", "storyboard", "render"):
                store.require(job, stage, approval_id(stage, directory, cfg))
        binding = read_json(directory / "notebook-settings.json")
        if binding["job"] != job:
            raise ValueError("Notebook settings belong to another job")
        if digest_inputs(directory, timeline, job, cfg) != binding["inputs"]:
            raise ValueError("Regenerate notebook package for current assets")
        bind_render(directory, binding["engine"], binding["backend"], binding["samples"])
        report = import_batch(args.file, directory / "frames", indices, timeline["size"],
                              expected={**binding, "renderer_kind": "gpu"})
        store.batch(job, indices[0], indices[-1], report["sha256"])
        write_json(directory / f"batch-{indices[0]:06}.json", report)
        pending = missing_frames(directory / "frames", timeline["size"], timeline["frame_count"], store.hashes(job))
        store.state(job, "RENDER_INTERRUPTED" if pending else "RENDERED")
        print_json({"verified_frames": len(indices), "remaining": len(pending)})
        return
    if command in ("render", "resume", "produce"):
        is_benchmark = (directory / "benchmark.json").exists()
        if not is_benchmark:
            for stage in ("script", "voice", "character", "storyboard", "render"):
                store.require(job, stage, approval_id(stage, directory, cfg))
        bound = directory / "render-settings.json"
        if is_benchmark:
            settings = read_json(directory / "benchmark.json")
        else:
            previous = read_json(bound) if bound.exists() else {}
            settings = {"engine": args.engine or previous.get("engine", "cycles"),
                        "backend": args.backend or previous.get("backend", "CUDA")}
        store.state(job, "RENDERING")
        try:
            if args.free_t4:
                remaining = render_free(store, job, directory, timeline, cfg["colab"], engine=settings["engine"],
                                        backend=settings["backend"], frame_limit=args.frame_limit,
                                        recover_only=getattr(args, "recover_only", False))
                if remaining:
                    store.state(job, "RENDER_INTERRUPTED", f"{remaining} frames remain")
                    print(f"{remaining} frames remain. Resume with --free-t4.")
                    return
            else:
                if args.frame_limit or getattr(args, "recover_only", False):
                    raise ValueError("--frame-limit and --recover-only require --free-t4")
                render_remote(store, job, directory, timeline, cfg["colab"], engine=settings["engine"],
                              backend=settings["backend"], benchmark=is_benchmark)
        except (Blocked, OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
            stage = "RENDER_INTERRUPTED" if bound.exists() else "GPU_UNAVAILABLE"
            store.state(job, stage, str(exc))
            raise
        store.state(job, "RENDERED")
        if command != "produce":
            return
    if command == "package":
        manifest = create_package(directory, timeline, job, directory / "render.zip", cfg["colab"]["max_package_bytes"])
        benchmark_path = directory / "benchmark.json"
        renderer = directory / "render-settings.json"
        settings = {"engine": "cycles", "backend": "CUDA"}
        if benchmark_path.exists():
            settings = read_json(benchmark_path)
        if renderer.exists():
            settings = read_json(renderer)
        notebook_settings(directory, manifest, settings, benchmark_path.exists())
        print_json(manifest)
    if command in ("export", "produce"):
        pending = missing_frames(directory / "frames", timeline["size"], timeline["frame_count"], store.hashes(job))
        if pending:
            raise Blocked(f"{len(pending)} frames are missing or invalid")
        store.state(job, "POST_PROCESSING")
        try:
            report = assemble(directory, timeline, timing, threads, cfg["video"]["font"], target, getattr(args, "music", None))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            store.state(job, "FAILED", str(exc))
            raise
        store.state(job, "QUALITY_CHECK")
        shutil.copyfile(directory / "frames/frame-000001.png", target.with_name("thumbnail.png"))
        reports = [read_json(path) for path in sorted(directory.glob("batch-*.json"))]
        report.update({
            "speech_source": timing["source"],
            "render_settings": read_json(directory / "render-settings.json"),
            "verified_gpu_frames": timeline["frame_count"],
            "gpu_batch_reports": len(reports),
            "peak_sampled_gpu_utilization_percent": max(
                (batch["peak_gpu_utilization_percent"] for batch in reports), default=None),
        })
        write_json(target.with_suffix(".qa.json"), report)
        store.state(job, "COMPLETED")
        print(target)
    elif command == "validate":
        print_json(validate_video(target, timeline["size"], fps, timeline["duration"], timeline["frame_count"], threads))


def digest_inputs(directory, timeline, job, cfg):
    import tempfile
    with tempfile.TemporaryDirectory(dir=directory) as scratch:
        target = Path(scratch) / "verify.zip"
        return create_package(directory, timeline, job, target, cfg["colab"]["max_package_bytes"])["inputs"]


def notebook_settings(directory, manifest, settings, benchmark):
    binding = {"job": manifest["job"], "inputs": manifest["inputs"], "engine": settings["engine"],
               "backend": settings["backend"], "samples": settings.get("samples", 4 if benchmark else 24)}
    target = directory / "notebook-settings.json"
    if target.exists() and read_json(target) != binding:
        raise ValueError("Notebook settings changed. Create a new job for revised inputs.")
    write_json(target, binding)


def cleanup(apply):
    temp = []
    for base in (ROOT / "jobs", ROOT / "outputs"):
        if base.is_dir():
            for path in base.rglob("*.partial.*"):
                if path.is_file() and not path.is_symlink() and not any(p.is_symlink() for p in path.parents if p != ROOT):
                    temp.append(path)
    if apply:
        for path in temp:
            path.unlink()
    print_json({"removed" if apply else "candidates": [str(p) for p in sorted(temp)]})


def main():
    args = options()
    cfg = load_config(args.config)
    command = args.command
    if command == "doctor":
        print_json(doctor(cfg))
    elif command == "setup":
        run("uv", "sync", "--locked", cwd=ROOT)
        run("npm", "ci", "--ignore-scripts", cwd=ROOT)
        print_json(doctor(cfg))
    elif command == "usage":
        print(Colab(cfg["colab"], "stickforge-usage").usage().strip())
    else:
        store = Store()
        if command == "list":
            print_json(store.list())
        elif command == "status":
            job_action(args, cfg, store)
        elif command == "create":
            print(store.create(args.topic, args.duration, cfg["video"]["fps"]))
        else:
            with production_lock():
                if command == "cleanup":
                    cleanup(args.apply)
                elif command == "gpu-test":
                    benchmark(args, cfg, store)
                else:
                    job_action(args, cfg, store)


if __name__ == "__main__":
    try:
        main()
    except Blocked as exc:
        print(f"Blocked: {exc}", file=sys.stderr)
        sys.exit(2)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
