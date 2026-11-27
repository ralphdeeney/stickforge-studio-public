#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."

case "${1:-}" in
    "") connect=false ;;
    --connect) connect=true ;;
    *) printf 'Usage: %s [--connect]\n' "$0" >&2; exit 2 ;;
esac

python3 - <<'PY'
import os
import shlex
from pathlib import Path

root = Path.cwd()
user_units = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'systemd/user'
user_units.mkdir(parents=True, exist_ok=True)
units = sorted(Path('restore/systemd').glob('*.service'))
prepared = {}
for template in units:
    lines = []
    for line in template.read_text().splitlines():
        if line.startswith("WorkingDirectory="):
            path = str(root).replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"')
            line = f'WorkingDirectory="{path}"'
        if line.startswith("ExecStart="):
            args = shlex.split(line.split("=", 1)[1])
            args = [arg.replace("/data/projects/stickforge", str(root), 1)
                    if arg.startswith("/data/projects/stickforge/") else arg for arg in args]
            escaped = [arg.replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"') for arg in args]
            line = 'ExecStart=:' + ' '.join('"' + arg + '"' for arg in escaped)
        lines.append(line)
    target = user_units / template.name
    if target.is_file() and target.read_text() != "\n".join(lines) + "\n":
        raise SystemExit(f"An existing unit differs: {target}. Move it before installing this restore.")
    prepared[target] = "\n".join(lines) + "\n"
for target, content in prepared.items():
    target.write_text(content)
PY
systemctl --user daemon-reload
systemctl --user enable --now stickforge-dashboard.service
if "$connect"; then
    systemctl --user enable --now stickforge-render-tunnel.service
fi
