#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."

uv sync --locked
npm ci --ignore-scripts
uv tool install google-colab-cli==0.8.0

blender_version=4.5.17
blender_archive="blender-${blender_version}-linux-x64.tar.xz"
blender_sha=b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d
if [[ ! -x ".tools/blender-${blender_version}-linux-x64/blender" ]]; then
    mkdir -p .tools
    (
        cd .tools
        curl -fL --retry 2 -o "$blender_archive" "https://download.blender.org/release/Blender4.5/$blender_archive"
        printf '%s  %s\n' "$blender_sha" "$blender_archive" | sha256sum -c -
        tar -xJf "$blender_archive"
        rm -- "$blender_archive"
    )
fi
uv run python studio.py doctor
