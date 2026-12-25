#!/usr/bin/env python3
# Copyright 2026 Bitwise Media Group
# SPDX-License-Identifier: MIT
"""Push a GitHub-signed (verified) commit to a PR branch via GraphQL createCommitOnBranch.

Use this instead of `git push` when the default branch requires signed commits and no
local signing key is available: GitHub signs commits created through this mutation with
its web-flow key, so they show as verified and fast-forward cleanly onto a protected
branch. The active `gh` account is the committer (so the push counts as that account's).

usage:
  push-signed-commit.py OWNER/REPO BRANCH EXPECTED_HEAD_OID "type(scope): summary"
      [--body TEXT] [--add REPO_PATH=LOCAL_FILE ...] [--delete REPO_PATH ...]

Prints "<new-oid> <commit-url>". Exits non-zero, publishing nothing, if the branch head
is no longer EXPECTED_HEAD_OID (re-read the head and retry) or the push is refused.
Writing under .github/workflows/ needs the token's `workflow` scope.
"""

import argparse
import base64
import json
import subprocess
import sys

p = argparse.ArgumentParser()
p.add_argument("repo")
p.add_argument("branch")
p.add_argument("head")
p.add_argument("headline")
p.add_argument("--body", default="")
p.add_argument("--add", action="append", default=[])
p.add_argument("--delete", action="append", default=[])
a = p.parse_args()

adds = []
for spec in a.add:
    path, local = spec.split("=", 1)
    with open(local, "rb") as f:
        adds.append({"path": path, "contents": base64.b64encode(f.read()).decode()})
if not adds and not a.delete:
    sys.exit("nothing to commit: pass --add and/or --delete")

message = {"headline": a.headline}
if a.body:
    message["body"] = a.body
inp = {
    "branch": {"repositoryNameWithOwner": a.repo, "branchName": a.branch},
    "expectedHeadOid": a.head,
    "message": message,
    "fileChanges": {"additions": adds, "deletions": [{"path": d} for d in a.delete]},
}
query = (
    "mutation($input: CreateCommitOnBranchInput!)"
    "{createCommitOnBranch(input:$input){commit{oid url}}}"
)
payload = json.dumps({"query": query, "variables": {"input": inp}})
r = subprocess.run(
    ["gh", "api", "graphql", "--input", "-"], input=payload, capture_output=True, text=True
)
if r.returncode:
    sys.exit(r.stdout + r.stderr)
out = json.loads(r.stdout)
if out.get("errors"):
    sys.exit(json.dumps(out["errors"]))
commit = out["data"]["createCommitOnBranch"]["commit"]
print(commit["oid"], commit["url"])
