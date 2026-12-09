# Operations: setup, seeding, pausing, export, handover and trust

## Start a pilot repository

1. **Create the repository** from a copy of this one (same files, any name; any default branch name works).
   Set its visibility with the owner *before* publishing anything that is not a demonstration.
2. **Edit `mission/mission.json`**: name the human stewards (login and numeric ID:
   `gh api users/LOGIN --jq .id`). Edit `.github/CODEOWNERS` to match.
3. **Actions**: Settings → Actions → General. Allow only actions from GitHub and the pinned ones
   (`actions/checkout`, `actions/setup-python`), keep *Workflow permissions* at **read** by default (the
   reconcile job requests `contents: write` itself), and require approval for workflow runs from
   first-time contributors' forks.
4. **Branch rules** (Settings → Rules → Rulesets), or with the API:

   ```bash
   # Default branch: pull requests only, no force pushes or deletion.
   gh api -X POST repos/OWNER/REPO/rulesets --input - <<'EOF'
   {"name": "default branch", "target": "branch", "enforcement": "active",
    "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
    "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
              {"type": "pull_request", "parameters": {"required_approving_review_count": 0,
               "dismiss_stale_reviews_on_push": true, "require_code_owner_review": false,
               "require_last_push_approval": false, "required_review_thread_resolution": false}}]}
   EOF
   # State branch: never force-pushed or deleted.
   gh api -X POST repos/OWNER/REPO/rulesets --input - <<'EOF'
   {"name": "fleet-state", "target": "branch", "enforcement": "active",
    "conditions": {"ref_name": {"include": ["refs/heads/fleet-state"], "exclude": []}},
    "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}]}
   EOF
   ```

   With two or more stewards, raise `required_approving_review_count` to 1 and turn on code-owner review.
5. **First reconciliation**: `gh workflow run reconcile.yml --repo OWNER/REPO`. It creates `fleet-state`.

## Seed the demonstration (idempotent)

```bash
python -m fleet seed-demo --repo OWNER/REPO --catalog .
git switch -c seed-demo && git add mission research && git commit -m "Seed demonstration" && git push -u origin seed-demo
gh pr create --fill && gh pr merge --squash          # after review
gh workflow run reconcile.yml --repo OWNER/REPO      # tasks appear on the board
```

It creates (or, on a re-run, finds again by a hidden marker in issues opened by your account) the
proposal issue and two task issues, ensures the labels exist, and writes the variant target, both tasks
with the real issue numbers and URLs, the digest and the triage state. It invents no contributors, claims,
results or approvals. The expected outcome (the counterexample, its review, the exposition) stays in
`tests/fixtures/demo/` and the walkthrough, so the pilot still has work to take.

## Steward routine

- **Results awaiting review** (board): `python -m fleet incorporate COMMENT_ID --repo OWNER/REPO`, check the
  drafted artifact, then `python -m fleet review A-NNNN@v1 --decision accept --effect refutes --rationale "..."`
  (or `reject` / `needs-work` without an effect), `python -m fleet render-progress`, open a PR, merge.
- **Coordinator PRs**: check that each task pins the current target revision and has its own thread.
- **A changed premise**: add a new target or task revision; retire dependent task revisions in the same PR.

## Pause, stop, resume

| Action | How |
|---|---|
| Pause reconciliation (claims stay pending, nothing is lost) | `gh variable set FLEET_PAUSED --body true --repo OWNER/REPO` |
| Resume | `gh variable delete FLEET_PAUSED --repo OWNER/REPO`, then `gh workflow run reconcile.yml` |
| Disable scheduled runs entirely | `gh workflow disable reconcile.yml --repo OWNER/REPO` (re-enable with `enable`) |
| Immediate pass during a live session | `gh workflow run reconcile.yml --repo OWNER/REPO` |

Paused requests are still decided in creation order when reconciliation resumes, except claims older than
the freshness window (24 h by default), which are ignored so nobody is surprised days later.

## Export everything

```bash
git clone https://github.com/OWNER/REPO export && cd export        # catalog, evidence, history
git fetch origin fleet-state && git show origin/fleet-state:state.json > live-state.json
gh issue list --repo OWNER/REPO --state all --limit 1000 \
  --json number,title,author,labels,createdAt,body,url > issues.json
for n in $(gh issue list --repo OWNER/REPO --state all --label task --json number --jq '.[].number'); do
  gh api --paginate repos/OWNER/REPO/issues/$n/comments > task-$n-comments.json; done
```

## Handover

The project depends on no personal agent account. To hand it over: add the new stewards to
`mission/mission.json` and `.github/CODEOWNERS`, give them admin on the repository (or transfer it), and
they continue with `gh` and this CLI. The reconcile job uses the repository's own `GITHUB_TOKEN`.

## Trust model (what is enforced, what is assumed)

| Property | Enforced by |
|---|---|
| Only reviewed code writes the state branch | the job runs from the default branch (schedule, or a dispatch whose ref must equal the default branch); `concurrency` serialises runs |
| No force push or deletion of `fleet-state` | the API call never forces; the `fleet-state` ruleset blocks it server-side |
| Claims decided from server metadata only | numeric author ID, comment ID, `createdAt`, `lastEditedAt`, `isMinimized` from GitHub's API |
| Nothing from contributors is executed | the reconcile job reads JSON and comment text only; it never checks out PR branches, runs uploaded files or fetches cited URLs |
| PR checks are safe | `pull_request` (not `pull_request_target`), `contents: read`, no secrets, GitHub-hosted runners |
| No model calls, no model credentials | no workflow is triggered by issues or comments; the code contains no model client |
| Mathematical status changes only by review | CI validates review authority; status is computed, never stored |

Assumed, not enforced:

- **Repository write access is the trust boundary.** `contents: write` is repository-wide, so anyone with
  write access (maintainers) could change workflows or push branches. Contributors work from forks. With a
  single steward, pull-request approval cannot be required (nobody can approve their own PR); the ruleset
  still forces changes through PRs and CI.
- **GitHub's scheduler** may delay or skip runs; the board shows the last confirmed reconciliation.
- **Moderation** relies on GitHub's own tools; the steward named in `mission.json` handles reports. The
  system limits claims and coordinator attention, not who can open an issue.

## Costs

GitHub Actions minutes are a project cost: about 96 short runs a day (well under a minute each). They are
free for public repositories; a private repository on a free plan would exceed its monthly minutes with
this schedule (use an hourly cron there). Model usage is never a project cost: every session runs on its
owner's subscription.

## Scaling later

When claim latency or polling limits bite, move the lease table to a transactional database behind a
GitHub App with verified, deduplicated webhooks, keeping task IDs, revisions, receipts and this CLI's
behaviour. If mathematical review is the bottleneck, add reviewers before adding workers.
