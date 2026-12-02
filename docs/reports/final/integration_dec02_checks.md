# PR #21: conflict-resolution checks

## Resolution

Yingxia authorized retaining the newer release implementations after checking
timestamps and content. This is not a recorded approval from Zizhang.

- Previous main CSV/rule-sheet integration: `09773f1`, 2026-11-30 00:22:13 US Eastern.
- Main project README update: `8e11d82`, 2026-11-30 22:30:47 US Eastern.
- Zizhang's cleaned release publish: `f423c4c`, 2026-12-01 21:31:25 US Eastern.

All seven conflicts have been resolved. The pipeline, CSV exporter and tests,
rule wording, generator and generated sheet match the release versions exactly.
README retains the combined project, deployment and validation documentation.
The ngrok deployment scripts and guide match main exactly. No payment logic,
model prompts or interpretation rules were newly designed during resolution.
See [the file-by-file plan](integration_dec02_plan.md).

## Verification

Checks ran in an isolated integration worktree, using Python 3.12.14 and the
existing project dependencies, with the integration source first on PYTHONPATH.

| Check | Observed result |
|---|---|
| Unresolved Git entries and diff whitespace checks | None; clean |
| Rule-sheet generator `--check` | Wording complete; generated file up to date |
| Code conflict files versus release | Byte-identical |
| Temporary-deployment files versus main | Byte-identical |
| README relative file links against merged tree | All resolve |
| Synthetic offline demo builder | 13 source rows, 12 claims, 11 shipments; 4 passed checks, 6 human review, 2 return suggested |
| Isolated synthetic review app | Started on a separate loopback port and returned HTTP 200; that process was stopped |
| CSV, category-review, deployment and other collected tests, excluding the browser test below | 1,203 passed; 77 skipped; 1 explicitly deselected; 127 warnings; 174.22 seconds |
| Client-confirmation browser round trip | Failed: headless Chrome did not start within the script's 20-second startup deadline; Node v24.20.0 |

The browser test was attempted in the initial full-suite run and separately after
diagnosis. It was not passed. The subsequent suite explicitly deselected that
known failing test; its successful result is not an all-tests-passed claim.
The 77 skips remain unverified coverage in this environment.

The first run inherited proxy environment variables: rehearsal checks refused
that configuration, and mocked local HTTP client tests could not initialize the
SOCKS transport without socksio. After removing the six proxy variables **only
from the synthetic/mocked test process**, the local-backend diagnosis passed 40
tests, and the remaining suite above passed. Project checks, machine settings
and the running deployment were not modified to bypass these failures.

No real held-out data or paid model reruns were used. The existing presentation
app and tunnel were not restarted. Synthetic example-fallback warnings are
retained in the test log. These checks verify software integration, not model
accuracy; the original held-out numbers cover v1.11, not the post-test v1.12 fix.

## Supplemental manual check

After the automated browser startup failure, Yingxia opened the generated
configuration-only confirmation page in her own Chrome, selected three synthetic
answers, added `Synthetic test` comments and exported JSON and text. She explicitly
confirmed in chat that all selections and comments persisted after refreshing.

The agent read the supplied JSON export and pasted text, then imported each using
the existing `scratch/client/import_feedback.py` `record` function into fresh
isolated outputs. Both restored exactly the same three item IDs, normalized
statuses and comments, dated 2026-12-02. Each import contained three items, with
no missing or duplicate items. The production feedback store was not changed;
these are test choices, not client approval of business rules.

Manual persistence and export/import consistency therefore passed. Refresh
persistence is user-confirmed, not agent-observed. The original automated browser
failure remains a failure; this manual check does not cover its no-storage case,
network-request assertions or JavaScript-error collection.

## Delivery state

PR #21 was subsequently merged into main as `5e7f91e`, and the presentation Mac
was fast-forwarded to that commit. No conflicts remain. A separate synthetic
batch was opened in the updated app and checked for review persistence and
Excel export. See [the post-merge handoff record](post_merge_handoff_check.md)
for observed results and the remaining public-tunnel startup limitation.
The earlier test results above describe the integration worktree at test time.

Status files checked, no change.
