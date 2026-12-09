# Verification record

What was checked offline, on GitHub, and with an actual provider client, and what is still open.
Pilot: <https://github.com/TomaszOdrzygozdz/community-prover> · live board:
[`fleet-state/BOARD.md`](https://github.com/TomaszOdrzygozdz/community-prover/blob/fleet-state/BOARD.md).

## Offline (local and in CI)

`python -m unittest discover -s tests` runs 56 tests on fixture identities (`*-fixture`, `carol-steward`)
and a fixture clock, with an in-memory GitHub. CI runs them on Python 3.11 and 3.13 for every push and PR.

| Acceptance test (assignment section 8) | Covered by |
|---|---|
| Simultaneous claims: one grant, a visible decision for the loser, replay gives the same result | `test_reducer.SimultaneousClaims` |
| Expiry, revisions and stale releases | `test_reducer.ExpiryRevisionsAndStaleReleases` |
| Recovery: failed page midway, rejected push, concurrent writer, crash after push, delayed run, throttling | `test_recovery` |
| Hostile or noisy input: quotes, edits, fake steward commands, unsafe markup, oversized text, unrelated issues, proposal floods, a busy thread | `test_commands`, `test_reducer.NoisyInput`, `test_hostile` |
| Opposing approaches; only the variant refuted, the original preserved | `test_cli.Offline` (the demo), `test_catalog.MathStatus` |
| Human + agent parity, no write access needed | `test_cli.Parity` |
| Exposition: links, review status, credit, generated graph cannot be hand-edited | `test_cli.Offline`, `test_catalog.ProgressBlock` |
| CLI without a model key; JSON errors; idempotent claim and submit; owner grant | `test_cli`, `test_hostile` (no model client in the code) |
| Workflow hardening and README entry links | `test_repository` |

`python -m fleet demo --offline` replays the whole story (suggestion → two tasks → claims, including a
rival, a quoted and a denied one → counterexample and failed approach → steward review → exposition). Its
coordinator and exposition texts are **recorded fixture outputs, labelled as such**; no model runs.

## On GitHub (2026-12-09, account `TomaszOdrzygozdz`)

| Step | Observation |
|---|---|
| Repository | public, default branch `main`; snapshot commits authored with the account's noreply address |
| Actions configuration | default token read-only; only GitHub-owned actions; SHA pinning required; approval required for first-time contributors' fork PRs |
| Rulesets | default branch: PRs only, no force push or deletion. `fleet-state`: no force push or deletion |
| `tests` workflow | passed on push and on PR #4 (Python 3.11 and 3.13) |
| State branch bootstrap | the first `reconcile` run created `fleet-state` with `state.json`, `BOARD.md` |
| Seed | `seed-demo` created #1 (proposal), #2 (T-001), #3 (T-002); a re-run reused all three and changed no file; merged through PR #4 |
| Claim | `fleet claim T-002` posted comment 7562723626 (pending); a retry returned the same comment without posting |
| Confirmation | after a manual dispatch, `claim --wait` saw `granted` 29 s after the claim was posted |
| Submit | posted `S-63e463c79c6d`; resubmitting returned `already-posted` with the same comment |
| Release | `released`; the board shows T-002 available again and the result under "Results awaiting review" |
| Edited command | a comment edited into `/claim T-002 v1` was recorded as `ignored` (GraphQL `lastEditedAt`), with T-002 free at the time |
| `reconcile` runs | every manual dispatch succeeded; see the scheduled-run row in "Still open" |

## With an actual provider client

The live CLI walkthrough above was driven by Claude Code (Opus 5.5) in the account owner's own session,
using the owner's GitHub CLI login. The CLI itself used no model key. The coordinator and exposition role
prompts have **not** yet been run as live sessions; only their recorded fixture outputs were used.

## Still open (live)

1. **Two accounts.** Contention between two real accounts, and a browser-only contributor claiming through
   the web UI, need a second GitHub account. Both are covered offline with fixture identities.
2. **Independent review.** The only steward also contributed the T-002 counterexample, so CI would (rightly)
   reject a `refutes` review from that account. Marking `EULER-NC@v1` refuted on the live pilot needs a
   second steward or listed reviewer.
3. **Scheduled runs.** Cron passes at minutes 7, 22, 37 and 52 are configured. Check the Actions tab for
   `schedule` events (GitHub can delay the first scheduled runs of a new repository).
4. **Coordinator and exposition sessions** with an owner-authorised client, run from `prompts/`.
5. **Research-pilot metrics** under the schedule: time until a claim is visible, overlapping work, time to
   human review, API throttling, the coordinator's triage backlog, and whether a newcomer can state the open
   question from PROGRESS.md alone.
