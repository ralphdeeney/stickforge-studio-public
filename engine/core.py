import contextlib
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import tomllib
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Blocked(RuntimeError):
    pass


def read_json(path):
    return json.loads(path.read_text())


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        name = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)


def write_json(path, value):
    atomic(path, (json.dumps(value, indent=2, allow_nan=False) + "\n").encode())


def load_config(path=ROOT / "config/studio.toml"):
    with path.open("rb") as handle:
        config = tomllib.load(handle)
    video, audio, colab = (config[k] for k in ("video", "audio", "colab"))
    if video["fps"] not in (24, 30) or not 1 <= video["threads"] <= 4:
        raise ValueError("FPS must be 24 or 30 and threads must be between 1 and 4")
    if video["preview_size"] not in ([180, 320], [360, 640], [540, 960]):
        raise ValueError("Invalid preview size")
    if video["production_size"] != [1080, 1920]:
        raise ValueError("Production size must be 1080 × 1920")
    if not 0.5 <= audio["pace"] <= 2 or not 0 <= audio["budget_usd"] < float("inf"):
        raise ValueError("Invalid audio pacing or budget")
    if not 1 <= colab["batch_frames"] <= 48 or not 1 <= colab["max_test_frames"] <= 48:
        raise ValueError("Invalid Colab batch or benchmark size")
    if not 1 <= colab["max_runtime_seconds"] <= 14400 or not 0 <= colab["transfer_retries"] <= 4:
        raise ValueError("Invalid Colab runtime or retry limit")
    if any(not 0 <= colab[key] < float("inf") for key in
           ("approved_t4_units_per_hour", "max_compute_units")):
        raise ValueError("Invalid compute-unit configuration")
    if not 0 < colab["max_package_bytes"] <= 25_000_000:
        raise ValueError("Invalid Colab package limit")
    return config


def secret(name):
    if os.environ.get(name):
        return os.environ[name]
    path = ROOT / ".env"
    if path.exists():
        if path.stat().st_mode & 0o077:
            raise ValueError("Set .env permissions to 600 before loading credentials")
        for line in path.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == name:
                return value.strip().strip("\"'")
    return ""


def run(*args, **kwargs):
    env = dict(os.environ)
    env.pop("DEEPGRAM_API_KEY", None)
    return subprocess.run(
        [str(arg) for arg in args], check=True, env=env, **kwargs
    )


@contextlib.contextmanager
def production_lock(root=ROOT):
    path = root / "storage/production.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Blocked("Another StickForge production command is active") from exc
        yield


class Store:
    def __init__(self, root=ROOT):
        self.root = root
        path = root / "storage/studio.sqlite"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, topic TEXT NOT NULL, duration INTEGER NOT NULL,
                fps INTEGER NOT NULL, stage TEXT NOT NULL, error TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP, updated TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS approvals (
                job TEXT REFERENCES jobs(id), stage TEXT, fingerprint TEXT,
                PRIMARY KEY(job, stage)
            );
            CREATE TABLE IF NOT EXISTS batches (
                job TEXT REFERENCES jobs(id), first INTEGER, last INTEGER, hashes TEXT,
                PRIMARY KEY(job, first, last)
            );
        """)

    def create(self, topic, duration, fps):
        if not topic.strip() or duration not in (5, 15, 30, 45, 60):
            raise ValueError("A topic and a supported duration are required")
        job = uuid.uuid4().hex[:12]
        with self.db:
            self.db.execute("INSERT INTO jobs(id, topic, duration, fps, stage) VALUES(?,?,?,?,?)",
                            (job, topic.strip(), duration, fps, "CREATED"))
        return job

    def get(self, job):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        if row is None:
            raise ValueError(f"Unknown job {job}")
        return dict(row)

    def list(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM jobs ORDER BY created, id")]

    def path(self, job):
        self.get(job)
        return self.root / "jobs" / job

    def state(self, job, stage, error=None):
        with self.db:
            self.db.execute("UPDATE jobs SET stage=?, error=?, updated=CURRENT_TIMESTAMP WHERE id=?",
                            (stage, error, job))

    def approve(self, job, stage, fingerprint):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO approvals VALUES(?,?,?)", (job, stage, fingerprint))

    def require(self, job, stage, fingerprint):
        row = self.db.execute("SELECT fingerprint FROM approvals WHERE job=? AND stage=?",
                              (job, stage)).fetchone()
        if row is None or row[0] != fingerprint:
            raise Blocked(f"Approve the current {stage} with studio.py approve --job {job} --stage {stage}")

    def batch(self, job, first, last, hashes):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO batches VALUES(?,?,?,?)",
                            (job, first, last, json.dumps(hashes)))

    def hashes(self, job):
        result = {}
        for row in self.db.execute("SELECT hashes FROM batches WHERE job=? ORDER BY rowid", (job,)):
            result.update(json.loads(row[0]))
        return result


def check_space(path, required):
    available = shutil.disk_usage(path).free
    if available < required:
        raise Blocked(f"Need {required:,} bytes of disk space, have {available:,}")
