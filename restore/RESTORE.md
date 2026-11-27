# Restore StickForge Studio

This is a snapshot of the working project, including source, data, job checkpoints, original kit, generated audio and video, and dashboard history. All paths in the steps below are relative to the extracted `stickforge/` directory.

## Restore the project

1. Extract `stickforge-complete.tar.gz` into a directory with enough space for the project and its toolchains. The original VM uses Debian 13, x86-64, at `/data/projects/stickforge`.
2. Make Node.js, npm, Python, uv, Git, curl, xz, FFmpeg with libass, Cairo, and DejaVu fonts available. See [the setup report](../SETUP_REPORT.md) for the original host and Colab setup.
3. Run `bash restore/provision-local.sh`. This installs the locked Python and Node dependencies, official Colab CLI 0.8.0, and the checksum-pinned Blender 4.5.17 binary.
4. Run `node restore/restore-secrets.mjs /path/to/stickforge-recovery-key.txt`. This decrypts the archive copy of `project-credentials.enc.json` and restores both project credentials with permissions `0600`. The recovery key is a separate file.
5. Run `uv run python -m dashboard.server` and open `http://127.0.0.1:8765/` on that machine. The output library restores with the completed videos, and the CLI job store restores with its verified local frame files.

## Restore the hosted dashboard

The Cloudflare DNS record, tunnel, and Access policy already exist in the Cloudflare account. Their configuration is in [deployment.json](deployment.json). The token is scoped to connecting this existing tunnel. DNS and Access administration require a Cloudflare account sign-in.

On a host with a systemd user manager, run `bash restore/install-user-services.sh --connect` after restoring secrets and dependencies to start the dashboard and connect the bundled cloudflared binary. Keep a single active dashboard origin when migrating. Two tunnel replicas on different filesystems can receive different requests, and preview jobs and files are local to the selected origin. Run the installer without `--connect` to start the dashboard alone. See `restore/systemd/` for the original units.

The dashboard uses an exact public host and same-origin requests. The tunnel validates the Cloudflare Access JWT before forwarding to the loopback origin. The public dashboard depends on a running host and connector.

## Account sign-ins and variables

| Setting | Source |
| --- | --- |
| Deepgram API key | `DEEPGRAM_API_KEY` in encrypted `.env`, or the process environment |
| Cloudflare connector token | Encrypted `storage/dashboard/cloudflare-tunnel.token`, passed through `--token-file` |
| Engine and quota limits | `config/studio.toml` |
| Public hostname | `--cloudflare-host render.litatech.xyz` |
| Local listening port | `8765` by default, or `--port` |
| Google Colab | ADC with official Colab CLI |
| Script drafting | Signed-in Codex CLI |

Sign in to Codex on the restored machine for script drafting. Install the Google Cloud CLI and run `./scripts/colab-login` if you need GPU rendering through Colab. The optional Colab MCP setup is documented in the setup report. Reauthorize those account sessions on the target host. Browser profiles, account passwords, and general account sign-in cookies or refresh tokens are outside this project bundle. Google Flow, Gemini narration, and Muse are outside the deployed project.

Keep the encrypted archive and recovery key separately. System package binaries, browser profiles, synced dependency directories, and unneeded temporary files are reproducible or host-specific and are outside this backup.
