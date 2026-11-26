import contextlib
import copy
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from engine.audio import alignment, parse_words, voice, wav_duration
from engine.characters import svg
from engine.core import ROOT, Blocked, Store, load_config, read_json, secret
from fixture_audio import fixture
from engine.post import assemble, captions
from engine.rendering import (Colab, create_package, frame_name, image_hash,
                              import_batch, missing_frames, preflight, render_remote, sha)
from engine.story import build_timeline, validate_schema, validate_timeline
from workers.colab import render_worker


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)

    def make_fixture(self):
        return fixture(self.root, 24, [180, 320])

    def make_batch(self, indices, directory, metadata=None):
        archive = directory / "batch.zip"
        frame = self.root / "temp.png"
        Image.new("RGB", (180, 320), "#184853").save(frame)
        data = frame.read_bytes()
        with zipfile.ZipFile(archive, "w") as out:
            for index in indices:
                out.writestr(frame_name(index), data)
            out.writestr("batch.json", json.dumps(
                {**(metadata or {}), "sha256": {frame_name(index): sha(data) for index in indices}}))
        return archive

    def test_configuration_and_secret_perms(self):
        self.assertEqual(load_config()["video"]["fps"], 24)
        path = self.root / ".env"
        path.write_text("STICKFORGE_TEST_KEY=test-value\n")
        with patch("engine.core.ROOT", self.root):
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                secret("STICKFORGE_TEST_KEY")
            path.chmod(0o600)
            self.assertEqual(secret("STICKFORGE_TEST_KEY"), "test-value")
            with patch.dict(os.environ, {"STICKFORGE_TEST_KEY": "from-env"}):
                self.assertEqual(secret("STICKFORGE_TEST_KEY"), "from-env")

    def test_script_and_timeline(self):
        timing, timeline = self.make_fixture()
        script = read_json(self.root / "script.json")
        validate_schema("script", script)
        self.assertEqual(timeline["frame_count"], 120)
        self.assertEqual(timeline["scenes"][1]["start_frame"], 52)
        camera = timeline["scenes"][0]["camera"]
        self.assertEqual(camera["position"], [5.9, -8.2, 3.1])
        self.assertEqual(camera["target"], [0, 0, 1.38])
        self.assertEqual(timeline["scenes"][1]["camera"]["position"], camera["end_position"])
        self.assertGreaterEqual(camera["vertical_fov"], 38)
        self.assertEqual(camera["vertical_fov"], timeline["scenes"][1]["camera"]["vertical_fov"])
        invalid = copy.deepcopy(timeline)
        invalid["scenes"][1]["start_frame"] += 1
        with self.assertRaisesRegex(ValueError, "contiguous"):
            validate_timeline(invalid)
        script["scenes"][0]["narration"] = "Other"
        with self.assertRaisesRegex(ValueError, "stale"):
            build_timeline(script, timing, 24, [180, 320])
        script["scenes"][0]["shot"] = "unregistered"
        with self.assertRaisesRegex(ValueError, "shot"):
            validate_schema("script", script)

    def test_character_asset_is_deterministic(self):
        self.make_fixture()
        first = (self.root / "assets/milo-confused-pointing-rest.png").read_bytes()
        self.make_fixture()
        self.assertEqual((self.root / "assets/milo-confused-pointing-rest.png").read_bytes(), first)
        self.assertNotEqual(svg("confused"), svg("happy"))
        self.assertNotEqual(svg("confused"), svg("confused", mouth=True))

    def test_speech_parser_and_alignment(self):
        words = [{"word": "milo", "start": 0.1, "end": 0.5, "confidence": 0.98},
                 {"word": "spun", "start": 0.51, "end": 0.9, "confidence": 0.71,
                  "punctuated_word": "spun!"}]
        response = {"results": {"channels": [{"alternatives": [{"words": words}]}]}}
        normalized = parse_words(response, 1.0)
        self.assertEqual(normalized[1]["punctuated_word"], "spun!")
        report = alignment("Milo turned.", normalized)
        self.assertEqual(report["differences"][0]["kind"], "replace")
        self.assertEqual(report["low_confidence"][0]["word"], "spun")
        words[1]["start"] = 0.4
        with self.assertRaises(ValueError):
            parse_words(response, 1.0)

    @unittest.skipUnless(Path("/usr/bin/ffmpeg").exists(), "FFmpeg is required")
    def test_speech_http_mock_and_disk_cache(self):
        timing, _ = self.make_fixture()
        wav = (self.root / "narration.wav").read_bytes()
        response = {"results": {"channels": [{"alternatives": [{"words": timing["words"]}]}]}}
        script = read_json(self.root / "script.json")
        cfg = dict(load_config()["audio"], budget_usd=0.01)
        cache = self.root / "cache"
        with patch("engine.audio.secret", return_value="mock"), patch(
                "engine.audio.request", side_effect=[wav, json.dumps(response).encode()]) as request:
            live_fixture = voice(self.root, script, cfg, 2, 5, cache)
            self.assertEqual([call.args[0] for call in request.call_args_list], ["speak", "listen"])
            processed_payload = request.call_args_list[1].args[3]
            self.assertEqual(processed_payload, (self.root / "narration.wav").read_bytes())
            self.assertGreater(wav_duration(processed_payload), 4.8)
        with patch("engine.audio.secret", return_value=""), patch("engine.audio.request") as request:
            cached = voice(self.root, script, dict(cfg, budget_usd=0), 2, 5, cache)
        request.assert_not_called()
        self.assertEqual(live_fixture["words"], cached["words"])

    def test_caption_highlight_and_escaping(self):
        path = self.root / "test.ass"
        words = [{"punctuated_word": "{Milo}", "start": .2, "end": .6},
                 {"punctuated_word": "tapped!", "start": .6, "end": .95}]
        captions(path, words, [180, 320], "DejaVu Sans")
        source = path.read_text()
        self.assertEqual(source.count("Dialogue:"), 2)
        self.assertIn("0:00:00.20,0:00:00.60", source)
        self.assertIn("MILO", source)
        self.assertNotIn("{MILO}", source)

    def test_packages_and_archive_safety(self):
        _, timeline = self.make_fixture()
        package = self.root / "render.zip"
        manifest = create_package(self.root, timeline, "sample-job", package, 2_000_000)
        with zipfile.ZipFile(package) as source:
            self.assertEqual(set(source.namelist()), {"manifest.json", *manifest["inputs"]})
            for name, checksum in manifest["inputs"].items():
                self.assertEqual(sha(source.read(name)), checksum)
        with zipfile.ZipFile(package, "a") as source:
            source.writestr("../escape", "bad")
        package.rename(self.root / "input.zip")
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            render_worker.prepare(self.root, manifest["inputs"])
        self.assertFalse((self.root.parent / "escape").exists())
        batch = self.make_batch([1], self.root)
        with zipfile.ZipFile(batch, "a") as source:
            source.writestr("../escape", "bad")
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            import_batch(batch, self.root / "frames", [1], [180, 320])

    def test_sqlite_and_corrupt_frame(self):
        store = Store(self.root)
        job = store.create("Original fiction", 5, 24)
        store.state(job, "SCRIPT_READY")
        store.approve(job, "script", "expected")
        reloaded = Store(self.root)
        self.assertEqual(reloaded.get(job)["stage"], "SCRIPT_READY")
        reloaded.require(job, "script", "expected")
        with self.assertRaises(Blocked):
            reloaded.require(job, "script", "different")
        frames = self.root / "frames"
        manifest = import_batch(self.make_batch([1, 2], self.root), frames, [1, 2], [180, 320])
        store.batch(job, 1, 2, manifest["sha256"])
        self.assertEqual(missing_frames(frames, [180, 320], 3, reloaded.hashes(job)), [3])
        (frames / frame_name(2)).write_bytes(b"corrupt")
        self.assertEqual(missing_frames(frames, [180, 320], 3, reloaded.hashes(job)), [2, 3])

    def test_colab_command_retry_and_budget(self):
        cfg = load_config()["colab"]
        cli = Colab(cfg, "stickforge-example")
        failure = subprocess.CalledProcessError(1, "colab", stderr="temporary network failure")
        with patch("engine.rendering.run", side_effect=[failure, subprocess.CompletedProcess("colab", 0, "ok")]) as run:
            with patch("engine.rendering.time.sleep"):
                self.assertEqual(cli.download("/content/frame.zip", self.root / "batch.zip"), "ok")
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[:5], ("colab", "--auth=adc", "download", "-s", "stickforge-example"))
        with patch("engine.rendering.run", side_effect=failure) as run, self.assertRaises(Blocked):
            cli.create()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[-2:], ("--gpu", "T4"))
        with patch.object(cli, "usage", return_value="Current balance: 2.00 compute units"):
            verified = preflight(cli, dict(cfg, approved_t4_units_per_hour=4, max_compute_units=1))
            self.assertEqual(verified["projected_units"], 1)
            with self.assertRaises(Blocked):
                preflight(cli, dict(cfg, approved_t4_units_per_hour=4, max_compute_units=0.5))

    def test_interrupted_remote_render_resumes_only_missing_frames(self):
        _, timeline = self.make_fixture()
        timeline["frame_count"] = 3
        store = Store(self.root)
        job = store.create("Resume fixture", 5, 24)
        cfg = dict(load_config()["colab"], batch_frames=2, approved_t4_units_per_hour=1, max_compute_units=1)
        downloads = iter([[1, 2], [3]])
        attempts = []
        binding = {}
        def upload(path, dest):
            with zipfile.ZipFile(path) as batch:
                identity = json.loads(batch.read("manifest.json"))
            binding.update(job=job, inputs=identity["inputs"], renderer_kind="gpu", samples=24,
                           engine="cycles", backend="CUDA")
        def download(remote, local):
            indices = next(downloads)
            self.make_batch(indices, local.parent, binding)
        def execute(code):
            if code.startswith("render_batch"):
                indices = [1, 2] if "[1, 2]" in code else [3]
                attempts.append(indices)
                if attempts == [[1, 2], [3]]:
                    raise Blocked("Interrupted simulated GPU")
            return ""
        with patch("engine.rendering.Colab") as adapter:
            client = adapter.return_value
            client.usage.return_value = "Current balance: 2.00 compute units"
            client.sessions.return_value = ""
            client.status.return_value = "IDLE"
            client.upload.side_effect = upload
            client.download.side_effect = download
            client.execute.side_effect = execute
            client.logs.return_value = "interrupted"
            with self.assertRaisesRegex(Blocked, "Interrupted"):
                render_remote(store, job, self.root, timeline, cfg)
            self.assertEqual(len(store.hashes(job)), 2)
            render_remote(store, job, self.root, timeline, cfg)
            self.assertEqual(attempts, [[1, 2], [3], [3]])
            self.assertEqual(len(store.hashes(job)), 3)
            self.assertEqual(client.stop.call_count, 2)

    @unittest.skipUnless(Path("/usr/bin/ffmpeg").exists(), "FFmpeg is required")
    def test_actual_ffmpeg_mp4_and_ffprobe(self):
        timing, timeline = self.make_fixture()
        frames = self.root / "frames"
        frames.mkdir()
        frame = frames / frame_name(1)
        Image.new("RGB", (180, 320), "#236c70").save(frame)
        for index in range(2, 121):
            (frames / frame_name(index)).hardlink_to(frame)
        result = assemble(self.root, timeline, timing, 2, "DejaVu Sans", self.root / "test.mp4")
        self.assertEqual(result["frames"], 120)
        self.assertEqual(result["duration"], 5)
        self.assertTrue(result["decoded"])


if __name__ == "__main__":
    unittest.main()
