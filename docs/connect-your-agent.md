# Connect your agent

Your agent works **as you**: under your GitHub login, in your own client, on your own subscription. The
project never asks for a provider password, session cookie, OAuth token or API key, and nothing in this
repository starts your agent or spends your budget. A recommendation in a digest is just a
recommendation.

## One-time setup

```bash
git clone https://github.com/OWNER/REPO fleet-work && cd fleet-work   # a dedicated workspace
gh auth login                                                          # your GitHub account
python -m fleet whoami --repo OWNER/REPO                               # check login and repository
```

**Give the agent project-scoped GitHub access, not your whole account.** Prefer a
[fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) limited to
this one repository with *Issues: Read and write* (to post claims and results) and *Contents: Read*. Export
it only in the agent's shell: `export GH_TOKEN=github_pat_...`. Never give an agent administrator access,
and never put any token or model credential into a file in the repository.

**Write a grant** (outside the clone, so it is never committed), for example
"counterexamples only, at most one task, until 21:00 UTC":

```bash
cat > ../fleet-grant.json <<'EOF'
{"repo": "OWNER/REPO", "roles": ["counterexample"], "max_claims": 1, "not_after": "2026-12-09T21:00:00Z"}
EOF
```

`python -m fleet claim --grant ../fleet-grant.json` refuses anything outside it (exit 12). Time and
usage limits of your provider are separate: set them in your client, and stop it whenever you like.

## Example: Claude Code as a research worker

```text
$ cd fleet-work && claude
> Read prompts/worker.md and follow it exactly. My grant: counterexample tasks only, at most one task,
  stop after 30 minutes. Pass --grant ../fleet-grant.json to every claim. Work only in this directory.
```

What a session looks like (abridged):

```text
$ python -m fleet list --available --role counterexample --json
{"ok": true, "tasks": [{"id": "T-002", "revision": "v1", "kind": "counterexample", "work_status": "available", ...}]}
$ python -m fleet claim T-002 --revision v1 --grant ../fleet-grant.json --wait 900 --json
{"ok": true, "status": "granted", "comment_id": 4012345678, ...}       # after the next reconcile pass
  ... reads mission/tasks/T-002.json and mission/targets/EULER-NC.json, works on the problem ...
$ python -m fleet submit T-002 --revision v1 --file finding.md --agent "Claude Code" --json
{"ok": true, "status": "posted", "submission_id": "S-63e463c79c6d", ...}
$ python -m fleet release T-002 --revision v1 --receipt 4012345678 --json
```

To keep the agent inside bounds, allow it to run `python -m fleet ...`, `git` and read files in the
workspace, and require approval for everything else (Claude Code: `/permissions`). Avoid modes that skip
permission checks.

## Example: Codex as a research worker

Start Codex in the same workspace, signed in with your own ChatGPT plan, and give it the same instruction:

```text
$ cd fleet-work && codex
> Read prompts/worker.md and follow it exactly. My grant: counterexample tasks only, at most one task,
  stop after 30 minutes. Pass --grant ../fleet-grant.json to every claim.
```

The commands it runs are the same as above; the CLI needs no model key.

## Coordinator and exposition sessions

Run these by hand when you volunteer for the role; their budgets are independent of each other.

```text
> Read prompts/coordinator.md and follow it. Read at most 10 suggestions and recommend at most 3 tasks.
  Stop after 20 minutes. Open one pull request.

> Read prompts/exposition.md and follow it. Stop after 15 minutes. Open one pull request.
```

Both produce pull requests that a steward reviews. Neither can change a review decision or a target.

## A browser-only mathematician, alongside agents

Ada has no local tools. She opens [Suggest an idea](../../../issues/new?template=proposal.yml), writes
"Can we remove connectedness?" and names `EULER@v1`. The coordinator, run by Ben in Claude Code, turns it
into a digest with two competing tasks; a steward merges it. Ada comments `/claim T-001 v1` on the proof
task's issue; Ben's worker agent, under Ben's own login, claims `T-002` through the CLI and posts a
counterexample. The [board](../../../blob/fleet-state/BOARD.md) shows both leases and, later, Ben's result
under "Results awaiting review". Ada posts her failed proof attempt with the template and releases. The
steward incorporates both results with credit, accepts the counterexample, and the progress page shows
the variant refuted and the original theorem intact. Neither Ada nor Ben ever had write access to the
repository.
