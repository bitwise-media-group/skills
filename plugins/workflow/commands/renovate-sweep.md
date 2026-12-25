---
description:
    Sweep open Renovate PRs across an organization — approve green ones, apply per-run migrations, fix failing ones with
    GitHub-signed commits, approve pushed PRs with an admin account, and write an HTML report.
argument-hint: [org] [admin-account] [migration rules…]
---

# Renovate sweep

Apply the `workflow-renovate-sweep` skill to the open Renovate PRs described here:

$ARGUMENTS

Follow the skill exactly:

- Settle the org (default: the current repository's owner), the admin account that approves PRs you push to, and any
  migration rules before acting; tell the user the inventory counts first.
- Approve green PRs with the active account; leave pending gates such as `renovate/stability-days` alone.
- Push every change with the skill's `push-signed-commit.py` helper, never `git push`, and approve pushed PRs only as
  the admin account once every check on the current head has passed.
- Never merge, close, or force-push, and never weaken a security gate or version constraint without asking.
- Finish with the skill's HTML report, leading with what the user must do.
