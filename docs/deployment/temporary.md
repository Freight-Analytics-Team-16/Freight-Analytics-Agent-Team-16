# Temporary presentation link

This deployment runs the current Python app on a team member's Mac and shares it through a Cloudflare Quick Tunnel with a separate password gate. It creates no paid hosting resource. Keep the Mac awake, connected and the terminal running during the presentation. This is a shared team workspace, not independent accounts or a hosted customer service.

## Start on the prepared Mac

Double-click `deploy/start_temporary.command`, or run from the repository:

```sh
.venv/bin/python deploy/temporary.py
```

The script reuses the freight app on port 8766, or starts it if that port is closed. It refuses to share an unrelated application on that port. The public address is printed once Cloudflare allocates it. Credentials are generated for each start and saved in `data/interim/local-preview/temporary-share.json` (file permissions 0600, git-ignored). Username: `team16`. Read the password locally; never put it in a commit or poster.

For the existing offline review demo instead, start that app as described in the README, on port 8767, then use:

```sh
.venv/bin/python deploy/temporary.py --backend-port 8767
```

The demo uses stored synthetic readings. It demonstrates reviewing and exporting; it does not demonstrate a live model call or measure model accuracy. The default port 8766 workspace supports uploading and processing, but real processing still requires the team's model API key in the existing git-ignored `.env` and may incur API costs. No key was configured during this task.

## On another Mac

Run `uv sync` first. Install the appropriate official [cloudflared binary](https://developers.cloudflare.com/tunnel/downloads/) into `data/interim/local-preview/tools/cloudflared`. The prepared Mac already has the Darwin arm64 binary, version 2026.11.2. Executables, logs, credentials and client files are not tracked in Git.

## Verify and stop

1. Open the printed HTTPS URL: without credentials, the browser must ask for a username and password.
2. Sign in and check the correct workspace appears. With synthetic input, verify upload/precheck, review/save and Excel export; real processing additionally needs an API key.
3. Repeat from another device or ask a teammate to open it. Keep the credentials within the team/client presentation audience.
4. Press Ctrl-C in the sharing terminal to revoke the URL. A subsequent start generates another URL and password. It leaves an already-running local app running; an app started by the sharing script is stopped with it.

Do not use a temporary URL in a permanently printed QR code. Create the URL on presentation day and distribute it digitally. The gateway is rate-limited only by the surrounding host/tunnel and is intended for a small supervised demonstration.

## Implementation and verification, 30 November 2026

The original parser/review code is unchanged. `deploy/gateway.py` requires credentials, rejects unexpected hosts and cross-site browser requests, enforces the upload limit, forwards only to a fixed loopback backend, and preserves download headers. It does not give the model network tools or file access. Review data remains in the existing local `data/` directory.

Hosting-boundary tests: **12 passed**, covering missing/wrong authentication, host rewriting, download headers, cross-site rejection, same-origin POST, oversized uploads, health checks and insecure startup configuration. These tests make no model call.

Cloudflare URL allocation was attempted from the assistant execution environment but failed with `lookup api.trycloudflare.com: no such host`. **No public URL is active or externally verified yet.** Run the launcher in a regular Mac Terminal to attempt the connection, then complete the browser and second-device checks above. If the same error persists there, the current network cannot establish this tunnel; do not describe the site as deployed.

The local Docker socket was inaccessible during an earlier hosting investigation. No container build was completed and no paid Render service was created. The paid-host configuration was removed after choosing this temporary approach. Status files checked, no change.

Official behavior and limitations: [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/). Quick Tunnels have no uptime guarantee and the hostname changes on each start.
