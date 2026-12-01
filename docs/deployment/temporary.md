# Temporary presentation link

This deployment runs the current Python app on a team member's Mac and shares it through a localhost.run SSH tunnel with a separate password gate. It creates no paid hosting resource. Keep the Mac awake, connected and the terminal running during the presentation. This is a shared team workspace, not independent accounts or a hosted customer service.

## Start on the prepared Mac

Double-click `deploy/start_temporary.command`, or run from the repository:

```sh
.venv/bin/python deploy/temporary.py
```

The script reuses the freight app on port 8766, or starts it if that port is closed. It refuses to share an unrelated application on that port. The public address is printed once localhost.run allocates it. Credentials are generated for each start and saved in `data/interim/local-preview/temporary-share.json` (file permissions 0600, git-ignored). Username: `team16`. The same credentials are printed in your local terminal. Never put them in a commit or poster.

For the existing offline review demo instead, start that app as described in the README, on port 8767, then use:

```sh
.venv/bin/python deploy/temporary.py --backend-port 8767
```

The demo uses stored synthetic readings. It demonstrates reviewing and exporting; it does not demonstrate a live model call or measure model accuracy. The default port 8766 workspace supports uploading and processing, but real processing still requires the team's model API key in the existing git-ignored `.env` and may incur API costs. No key was configured during this task.

## On another Mac

Run `uv sync` first. The default provider uses macOS's built-in SSH client and needs no tunnel executable or account. It connects as `nokey@localhost.run`, isolates itself from personal SSH configuration/keys/agents, and stores the server host key in the git-ignored runtime folder. The existing authentication gateway remains in place.

Cloudflare remains an explicit fallback (`--provider cloudflare`), requiring its official executable at `data/interim/local-preview/tools/cloudflared`. It is not the default: the user's native Terminal received a Cloudflare provisioning HTTP 429 error.

## Verify and stop

1. Open the printed HTTPS URL: without credentials, the browser must ask for a username and password.
2. Sign in and check the correct workspace appears. With synthetic input, verify upload/precheck, review/save and Excel export; real processing additionally needs an API key.
3. Repeat from another device or ask a teammate to open it. Keep the credentials within the team/client presentation audience.
4. Press Ctrl-C in the sharing terminal to revoke the URL. A subsequent start generates another URL and password. It leaves an already-running local app running; an app started by the sharing script is stopped with it.

Do not use a temporary URL in a permanently printed QR code. Create the URL on presentation day and distribute it digitally. The gateway is rate-limited only by the surrounding host/tunnel and is intended for a small supervised demonstration.

## Implementation and verification, 30 November 2026

The original parser/review code is unchanged. `deploy/gateway.py` requires credentials, rejects unexpected hosts and cross-site browser requests, enforces the upload limit, forwards only to a fixed loopback backend, and preserves download headers. It does not give the model network tools or file access. Review data remains in the existing local `data/` directory.

Hosting-boundary tests: **12 passed**, covering missing/wrong authentication, host rewriting, download headers, cross-site rejection, same-origin POST, oversized uploads, health checks and insecure startup configuration. These tests make no model call.

The first Cloudflare attempt failed on DNS in the assistant execution environment. A subsequent attempt in the user's Terminal reached Cloudflare but returned HTTP 429 (`Tunnelstore request failed`). The default was therefore switched to localhost.run. Direct SSH from the assistant environment also cannot resolve external DNS, so the new provider needs a connection attempt from the user's normal Terminal. **No public URL is active or externally verified yet.** Run the launcher in a regular Mac Terminal to attempt the connection, then complete the browser and second-device checks above. If the same error persists there, the current network cannot establish this tunnel; do not describe the site as deployed.

The local Docker socket was inaccessible during an earlier hosting investigation. No container build was completed and no paid Render service was created. The paid-host configuration was removed after choosing this temporary approach. Status files checked, no change.

Official behavior and limitations: [localhost.run SSH tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/). Quick Tunnels have no uptime guarantee and the hostname changes on each start.

Native Terminal connection reached localhost.run and received a registered `.app.lhr.life` address. Initial URL parsing missed that nested domain; corrected and verified against the actual log. End-to-end authenticated external access still awaits a fresh launcher run.
