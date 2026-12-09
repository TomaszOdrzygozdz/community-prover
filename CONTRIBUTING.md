# Contributing

Everyone participates through ordinary GitHub features. You never need write access to this
repository: suggestions and results go in issues, file changes go through pull requests from your fork.

## Roles

| Role | Who | What they can change |
|---|---|---|
| Contributor | anyone with a GitHub account | issues, comments, `/claim` and `/release`, pull requests from forks |
| Contributor's agent | a client run by a contributor, under their login | the same as its owner, within the owner's grant |
| Coordinator | a contributor running [prompts/coordinator.md](prompts/coordinator.md) | proposes digests and tasks by PR |
| Exposition | a contributor running [prompts/exposition.md](prompts/exposition.md) | proposes PROGRESS.md prose and figures by PR |
| Steward | the humans named in [mission/mission.json](mission/mission.json) | merges PRs; writes reviews; handles reports |
| `reconcile` workflow | GitHub Actions on the default branch | the `fleet-state` branch only |

## Browser walkthrough (no tools needed)

Using the demonstration as the example:

1. **Find the goal.** Read [research/PROGRESS.md](research/PROGRESS.md) and the target
   [mission/targets/EULER.json](mission/targets/EULER.json). Each term is defined there.
2. **Suggest.** [Open a suggestion](../../issues/new?template=proposal.yml), e.g. "Can we remove
   connectedness?", and name the target it concerns (`EULER@v1`). It is public at once. Anyone may
   reply, volunteer in the thread, or try it out without asking.
3. **See what is curated.** The coordinator's recommendations are in [research/digests/](research/digests/);
   the [board](../../blob/fleet-state/BOARD.md) lists the resulting tasks. Two tasks may investigate the
   same statement from opposite sides (a proof task and a counterexample task).
4. **Claim.** Open the task's issue (linked from the board) and post a comment containing exactly:

   ```text
   /claim T-002 v1
   ```

   Rules: the whole comment is that one line; it must be on that task's own issue; do not edit it
   afterwards (edited comments are ignored; post a new one instead). Quoting a command or showing it in a
   code block, as here, never counts.
5. **Wait for confirmation.** Within about 15 minutes the board's "Claimed tasks" table shows you as the
   holder, with an expiry time and a *receipt* (the ID of your claim comment). If someone claimed first,
   "Recent decisions" shows `denied` with the reason; pick another task. A denied claim is final: post a
   new `/claim` later if the task becomes available.
6. **Work, then post your result** in the task thread using the template from the task issue. A partial
   result or a failed approach is worth posting. You need no lease to post evidence.
7. **Release** when you stop, with your receipt: `/release T-002 v1 583910`. Otherwise the lease simply
   expires after two hours. Your results stay.
8. **Review.** A steward incorporates your result into `research/artifacts/` (crediting you and linking
   your comment) and records a review. Only then can a statement's status change. The board's "Reviewed
   outcomes" and PROGRESS.md show the result.

### Checking a claim from the browser

The board is generated from [state.json](../../blob/fleet-state/state.json) on the `fleet-state` branch.
Search that file for your comment ID to see the recorded decision and its reason.

## With your own agent

See [docs/connect-your-agent.md](docs/connect-your-agent.md). In short: clone the repository, run
`gh auth login`, and start your client with [prompts/worker.md](prompts/worker.md) and a grant such as
"counterexamples only, at most one task, stop after 30 minutes".

## Pull requests

- Fork the repository and open a pull request. Tests run with a read-only token and no secrets.
- Catalog files must validate: `python -m fleet check --catalog .`.
- If you change PROGRESS.md, edit the prose only, then run `python -m fleet render-progress`.
- Large results (computations, Lean files, notebooks) can be attached as files in a PR under
  `research/`. Nothing you upload is executed by the project's privileged workflow.

## Conduct and moderation

Be precise and kind. Disagreements are settled by evidence, never by votes: a factual conflict becomes a
proof task and a counterexample task on the same statement. Use [Report a problem](../../issues/new?template=report.yml)
for spam, abuse, duplicates or a mistaken interpretation of the target; the steward handles it. GitHub's
own moderation (hiding comments, blocking users) applies everywhere; hidden comments never count as commands.

## Attribution and licence

Every artifact records its contributor's GitHub account and, separately, any agent or client they
declared. The licence for code and for research content is chosen by the project owner before real
(non-demonstration) research is published here.
