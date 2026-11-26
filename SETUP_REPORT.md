# Setup report

Initial host audit on 2026-11-26 found Debian 13.7, Linux x86-64, four logical CPUs, 7.8 GiB RAM and 9.9 GiB free on the persistent /data volume. Node 22.23.3, npm 10.9.9, Python 3.13.5, Git, uv and Codex 0.171.0 were present. HTTPS access to the kit website and vendor documentation, release servers and registries worked. After setup and the CPU preview, about 7.8 GiB remained free.

Installed FFmpeg and FFprobe 7.1.5 from Debian. Installed official Colab CLI 0.8.0 in a uv tool environment, Python libraries in .venv and the pinned Three.js dependency in node_modules. Verified Blender 4.5.17 LTS and Google Cloud SDK 594.0.1 against publisher SHA-256 checksums and unpacked both under .tools. Setup provisioned no Google runtime. A later test made one Aura request and one Nova request using the supplied key and the confirmed free-credit balance.

## Reproduce local setup

```sh
cd /data/projects/stickforge
sudo apt-get install -y --no-install-recommends ffmpeg
uv tool install google-colab-cli==0.8.0
uv sync --locked
npm ci --ignore-scripts
mkdir -p .tools
cd .tools
curl -fLO https://download.blender.org/release/Blender4.5/blender-4.5.17-linux-x64.tar.xz
echo 'b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d  blender-4.5.17-linux-x64.tar.xz' | sha256sum -c
tar -xJf blender-4.5.17-linux-x64.tar.xz
cd ..
uv run python studio.py doctor
```

## Authorize the official Colab CLI

The SDK is already available on the VM at `.tools/google-cloud-sdk/bin/gcloud`. Use the Instabox terminal and its browser. When the desktop browser is inaccessible, `./scripts/colab-login --no-launch-browser` starts the headless code flow. Open the displayed Google authorization URL on a trusted device and enter the returned one-time code at the CLI prompt. This route succeeded on Instabox. Google also documents the `--no-browser` remote bootstrap flow. If Google prompts for an OAuth client ID for the Colab scope, use an authorized Desktop OAuth client JSON with `--client-id-file` and store it securely outside this repository. [Google ADC login reference](https://cloud.google.com/sdk/gcloud/reference/auth/application-default/login) · [Official Colab operator instructions](https://github.com/googlecolab/google-colab-cli/tree/main/skills/colab-operator)

```sh
cd /data/projects/stickforge
./scripts/colab-login
colab --auth=adc sessions
colab --auth=adc usage
```

Check your subscription, T4 eligibility, compute-unit balance and authorized workload. Set `approved_t4_units_per_hour`, `max_compute_units` and `max_runtime_seconds` in the project configuration to values you approve. Keep separate notes on account eligibility and applicable restrictions. The program bounds session time and compares projected consumption with the approved cap and reported balance. Actual charge depends on the account and runtime. [Colab FAQ](https://research.google.com/colaboratory/faq.html) · [Google Colab CLI](https://github.com/googlecolab/google-colab-cli)

For a manually initiated test, create a package with `gpu-test --prepare-only`. Open [render.ipynb](workers/colab/render.ipynb) in Colab, select the approved GPU, upload the package and accompanying `notebook-settings.json`, run the cells and download the batch. Return the batch to the matching job with `import-batch --job JOB_ID --file batch.zip --frames 1`. Then disconnect and delete the Colab runtime. GPU benchmark jobs keep their results under `jobs/JOB_ID/`.

## Hosted MCP

Codex 0.171.0 has a global Streamable HTTP entry named colab for the official endpoint. Use the following configuration on this VM.

```toml
[mcp_servers.colab]
url = "https://colaboratory.googleapis.com/mcp"
http_headers_helper = "/data/projects/stickforge/scripts/colab-mcp-headers"
```

The helper uses the existing Google ADC login to get a short-lived token. Codex expects a command string. After fixing the helper format, `codex mcp list` succeeded and a fresh Codex app-server loaded all ten Colab tools. Google returned HTTP 403 on a subscription query because the call lacked a Google Cloud quota project. Account calls require an approved existing project with the relevant API access and permissions. The CLI uses the same Google login independently of the MCP quota project. [Colab MCP reference](https://developers.google.com/colab/api/reference/mcp) · [Google MCP authentication](https://docs.cloud.google.com/mcp/set-up-authentication-mcp-servers) · [Codex MCP configuration](https://developers.openai.com/codex/mcp/)

## Enable Deepgram

Provide `DEEPGRAM_API_KEY` through your secret environment, or create a permission-600 `.env` locally from `.env.example`. Set a positive, explicitly approved `audio.budget_usd` to enable new API requests. Use `voice --dry-run` to estimate cost without sending speech data. The default model is provisional pending voice tests. Rates in the configuration use the published Aura-2 pay-as-you-go rate and the regular Nova-3 monolingual rate rather than promotional pricing. [Deepgram pricing](https://deepgram.com/pricing) · [Aura REST](https://developers.deepgram.com/docs/text-to-speech) · [Nova prerecorded audio](https://developers.deepgram.com/docs/pre-recorded-audio)

Job `a4056a72fffd` used a local job-specific configuration capped at $0.003 in estimated speech usage. The provider accepted the account key. A read-only billing balance check returned HTTP 403 for this key. The account owner confirmed free credits and disabled paid overage before speech calls. The checked-in budget remains zero.
