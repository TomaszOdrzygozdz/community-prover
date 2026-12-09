# Digests

A digest is the coordinator's short, reviewed recommendation of what deserves attention next.
It is published as a pull request and merged by a steward. Format (one section per entry):

```markdown
## <proposal or task title> (<link to the issue>)

**Why:** why it is worth attention now.
**Next experiment:** one specific next step (often: the tasks to open).
**Would change our mind:** the evidence or question that would change this recommendation.
```

`triage.json` records where triage stopped (`last_issue_seen`) and which proposals each digest
considered, so the next session starts with new suggestions and then rotates through older ones.
A digest is never a mandatory prompt: anyone may work on an unpromoted proposal.
