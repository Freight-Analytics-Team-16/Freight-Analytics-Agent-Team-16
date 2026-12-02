# Temporary presentation link — current provider: ngrok

The default provider is now **ngrok free**, retaining the existing password gate. A free ngrok account and an authtoken are required; no paid subscription is created. The Mac must stay awake and connected with the terminal running. The official ngrok executable (3.39.13, Darwin arm64) is installed locally in git-ignored `data/interim/local-preview/tools/`.

## Choose what the public link opens

Read the [two startup modes in README](../../README.md#choose-a-startup-mode) first. The public link forwards to one backend on port 8766. It does not select a mode or include the demo data automatically.

- For **new Excel uploads**, start `.venv/bin/python -m freight_lineitems.review_app --port 8766` in the repository. Shipments should show **Import an export**. New cloud processing also requires the private model key and budget described in README.
- For a **no-key review demonstration**, build the synthetic run once and start the `--db .../demo-offline/run.sqlite` command from README. This mode intentionally has no import entry.
- Leave the chosen app running, then run the sharing launcher in a second terminal. It reuses a healthy app on 8766. If none is running, the launcher starts import mode itself.
- To switch modes, stop sharing first, stop the old app if it was started separately, start the chosen app and restart sharing. Existing data/reviews remain on disk. Use the newly printed password; the URL always follows the selected backend mode.

A fresh clone has neither the presenter's private ngrok settings nor their local saved runs. Follow the setup below, and use the URL printed by your own account rather than assuming the presenter's address belongs to your machine.

## Start

For the saved synthetic **offline review demo**, use `./deploy/start_offline.command` instead of the generic
launcher. Stop any currently running sharing command with Ctrl-C first. The offline launcher owns both the app
on port 8767 and the sharing process in the same terminal, preserves saved reviews, and refuses to share an import
workspace by mistake. Keep that terminal open. It prefers this Mac's existing `demo-after-merge-20261202` run;
otherwise it uses `demo-offline` and builds that synthetic run only if missing. No model key or inference is used.
Do not use only `--backend-port 8767` to select offline mode: a port number alone does not select a saved run.

On a fresh clone, first run `uv sync`, then download the appropriate [official ngrok executable](https://ngrok.com/download/mac-os) into `data/interim/local-preview/tools/ngrok`. The preconfigured Mac already has it.

1. Sign up/sign in at https://dashboard.ngrok.com/ using the free plan.
2. Open https://dashboard.ngrok.com/get-started/your-authtoken and copy your authtoken.
3. Stop the old sharing launcher with Ctrl-C. Run `./deploy/start_temporary.command` in the repository.
4. On the first run, paste the authtoken at the hidden terminal prompt and press Enter. The token is saved only to git-ignored `data/interim/local-preview/ngrok.yml`, mode 0600. It is not placed in shell history or committed.
5. Once connected, the terminal prints the HTTPS address and the separate application username/password. Keep the terminal open. Use those credentials for the shared app, not the ngrok authtoken.

Ngrok request inspection is disabled. The existing parser and local database storage remain unchanged. Uploaded documents are still transmitted through the tunnel provider. Use synthetic presentation input for the demonstration. Actual model processing still needs the model API key and can incur API charges, independently of the free tunnel.

The free plan includes an assigned development domain and HTTPS. It has usage quotas and a browser warning page; click Visit Site to proceed. No automatic timeout is imposed by the free plan, but local app/network availability still controls access. See https://ngrok.com/docs/pricing-limits/free-plan-limits .

## Verification and limitations

The original gateway checks passed (12 tests). Provider parsing and command-construction checks now pass 10 tests, including ngrok addresses and disabled inspection. No model or held-out-data test is part of this work.

Cloudflare returned HTTP 429 in the user's Terminal. Localhost.run allocated a domain after correcting nested-domain parsing, but both the user's browser and external probes encountered TLS protocol errors. Direct authenticated access to the local gateway returned HTTP 200 with the full app page. This establishes local app/gateway functionality; it does not establish the root cause of the external TLS failure. The localhost.run and Cloudflare providers remain explicit command-line options, not defaults.

**Presentation access established on 30 November 2026:** the host user opened the password-protected ngrok site, and Kylie confirmed access from her side. The configured development address is https://gallery-hypnotize-bonanza.ngrok-free.dev . Credentials stay private. This confirms page access, not live-model extraction accuracy or complete online workflow acceptance. The model API key was not configured during this setup. Verify any remaining live-processing and import/export acceptance checks before presenting. Press Ctrl-C to stop sharing.

No paid Render resource was created. The deployment adapter leaves the parser/review logic unchanged. Status files checked, no change.
