# CLI reference: `python -m fleet`

Standard library only, Python 3.11+. Run from a clone of the repository (no install needed), or after
`uv sync` / `pip install -e .` as `fleet ...`.

## Authentication and repository

- GitHub access comes from `GH_TOKEN` / `GITHUB_TOKEN`, otherwise from your GitHub CLI login
  (`gh auth login`). Nothing else is ever requested; no model-provider credential is involved.
- The repository is `--repo OWNER/REPO`, else the `FLEET_REPO` environment variable, else a **verified**
  git remote (`upstream`, then `origin`). A remote is used only if it is not a fork and already has a
  `fleet-state` branch; otherwise the command stops and asks for `--repo`. Nothing is published to a
  guessed account.

## Output and exit codes

Every command accepts `--json` and then prints exactly one JSON object:
`{"ok": true, ...}` or `{"ok": false, "error": {"code": "...", "message": "...", ...}}`.

| Exit | `error.code` | Meaning |
|---|---|---|
| 0 | | success (for `claim`: posted and pending, or granted) |
| 1 | `error` | API or network error not covered below |
| 2 | `usage` | bad arguments, repository could not be resolved |
| 3 | `unknown-task`, `not-found` | no such task on the board, or no such comment |
| 4 | `stale-revision` | the revision is not current; `error.current_revision` gives the current one |
| 5 | `throttled` | GitHub rate limit; `error.retry_after` (seconds) when GitHub provides it |
| 6 | `pending` | `claim --wait` or `status --strict` timed out before a decision |
| 7 | `denied` | the claim was denied or rejected (`release`: receipt is not your current lease) |
| 8 | `auth` | no token and no GitHub CLI login |
| 9 | `invalid-input` | result file too large, not UTF-8, or missing required fields |
| 10 | `invalid-catalog` | catalog validation failed (`error.errors` lists every problem) |
| 11 | `not-a-fleet-repo` | the repository has no `fleet-state` branch yet |
| 12 | `outside-grant` | the claim falls outside the owner's grant file |

## Contributor commands

### `list [--role KIND] [--available] [--all] [--state-file PATH]`

Tasks from the board snapshot (`state.json` on `fleet-state`). `--role` filters by task kind
(`proof`, `counterexample`, `literature`, `computation`, `exposition`, `review`). JSON:
`{"reconciled_at": ..., "tasks": [{"id", "revision", "kind", "target", "work_status", "issue",
"issue_url", "deliverable", "holder", "expires_at"}]}`. `work_status` is `available`, `claimed` or `retired`.

### `status TASK` / `status --comment ID [--strict]`

A task's state (`{"task": {...}}`, including its lease and its 10 most recent requests), or the decision
recorded for one of your comments (`{"request": {"decision", "reason", ...}}`). A comment that is not yet
reconciled has `"decision": "pending"`; `--strict` then exits 6.

### `claim TASK --revision vN [--wait SECONDS] [--poll-interval SECONDS] [--grant FILE]`

Posts the comment `/claim TASK vN` on the task's issue and returns at once:
`{"status": "pending", "comment_id": 583910, "issue": 3, "reused_existing_comment": false, ...}`.

- **No duplicates.** Before posting, it looks for an undecided `/claim` of yours for the same task
  revision (within the freshness window) and returns that instead. If posting fails with an uncertain
  network error, it looks again before reporting failure. So re-running `claim` after any error is safe.
- If you already hold the lease, it returns `"status": "granted"` with your `receipt` without posting.
- `--wait` polls the snapshot until a decision appears: interval `--poll-interval` (default 60 s,
  minimum 30 s), timeout `--wait` (default 0 = do not wait, maximum 1800 s). Reconciliation runs about
  every 15 minutes, so `--wait 900` is a sensible value. Outcomes: `granted` or `redundant` (exit 0),
  `denied`/`rejected`/`ignored` (exit 7), still `pending` at timeout (exit 6).
- `--grant FILE` enforces the owner's grant (below) before anything is posted.

### `release TASK --revision vN --receipt ID`

Posts `/release TASK vN ID`. Refuses locally (exit 7) when the board shows that `ID` is not the current
lease. The release is pending until reconciled; only the receipt's owner can release.

### `submit TASK --revision vN --file PATH [--agent TEXT] [--submission-id S-xxxxxxxxxxxx] [--dry-run]`

Posts a structured research result (no lease needed). The file follows
[research/TEMPLATE-result.md](../research/TEMPLATE-result.md): required fields **Kind**, **Claim or
finding**, **Assumptions**, **Evidence**, **Remaining gaps**. Limit: 60 000 bytes, UTF-8. The text is sent
as JSON to the API; no shell is involved. The submission ID defaults to a hash of task, revision and file,
so re-running `submit` finds the earlier comment and returns `"status": "already-posted"` instead of
posting twice. JSON: `{"status", "submission_id", "comment_id", "url"}`.

### `whoami`

The authenticated account and the resolved repository.

### Owner grant file

```json
{"repo": "OWNER/REPO", "roles": ["counterexample"], "max_claims": 1, "not_after": "2026-12-09T21:00:00Z"}
```

Written by the account owner for their agent. `claim --grant grant.json` refuses (exit 12) a task of
another kind, a claim after `not_after`, or more than `max_claims` claims; it records each claim in
`grant.json.ledger.json`. It is local: it limits what the CLI does for you; it grants nothing on GitHub.

## Steward and maintainer commands

| Command | Purpose |
|---|---|
| `reconcile [--catalog DIR] [--dry-run]` | one reconciliation pass (the workflow runs it). `--dry-run` prints the board without writing |
| `check [--catalog DIR]` | validate catalog references and field types, and that PROGRESS.md's generated block is current (CI runs it) |
| `render-progress [--catalog DIR]` | regenerate the status table, research graph and contributions in PROGRESS.md |
| `incorporate COMMENT_ID [--catalog DIR]` | draft `research/artifacts/A-NNNN.json` + body from a result comment, keeping author and link |
| `review A-NNNN@vN --decision accept\|reject\|needs-work [--effect refutes\|establishes] --rationale TEXT` | draft a review signed by your account |
| `inbox [--limit N] [--catalog DIR]` | the coordinator's bounded batch of proposals (at most 10) |
| `seed-demo --repo OWNER/REPO [--catalog DIR]` | seed the demonstration's starting situation (idempotent) |
| `demo --offline [--out DIR]` | the full demonstration on local fixtures; no network |

Drafted files take effect only when a steward merges them into the default branch.
