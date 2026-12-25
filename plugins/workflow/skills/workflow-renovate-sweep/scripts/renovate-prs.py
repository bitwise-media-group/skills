#!/usr/bin/env python3
# Copyright 2026 Bitwise Media Group
# SPDX-License-Identifier: MIT
"""Inventory open Renovate PRs across an org and classify their checks.

usage:
  renovate-prs.py ORG [--visibility public|private|all] [--author-pattern renovate]
                      [--out FILE.json]

Prints one TSV row per PR -- class, url, title, mergeable, reviewDecision, head oid,
non-passing checks -- sorted by class, and writes the full records to --out (default
renovate-prs.json). Classes:

  green     every check run and status context passed (success / skipped / neutral)
  pending   nothing failed, but something is queued or in progress (for example
            renovate/stability-days) -- not green yet, so not approvable
  failing   at least one check failed, was cancelled, timed out or needs action
  nochecks  the head commit has no checks at all
  locked    the repository is archived, so its PRs cannot be reviewed

PR statuses are fetched with GraphQL in chunks of 10 PRs: larger queries 502.
"""

import argparse
import json
import re
import subprocess
import sys

OK = {"SUCCESS", "SKIPPED", "NEUTRAL"}
FIELDS = (
    "url title headRefName isDraft mergeable reviewDecision baseRefName "
    "repository{isArchived} "
    "commits(last:1){nodes{commit{oid statusCheckRollup{state contexts(first:100){nodes{"
    "__typename ... on CheckRun{name conclusion status detailsUrl} "
    "... on StatusContext{context state targetUrl}}}}}}}"
)


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    return r.stdout


def classify(pr):
    if pr["repository"]["isArchived"]:
        return "locked", []
    roll = pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]
    if not roll:
        return "nochecks", []
    bad, waiting = [], False
    for n in roll["contexts"]["nodes"]:
        if n["__typename"] == "CheckRun":
            c = n["conclusion"]
            if c is None:
                waiting = True
                bad.append(f"{n['name']}={n['status']}")
            elif c not in OK:
                bad.append(f"{n['name']}={c}")
        elif n["state"] != "SUCCESS":
            waiting |= n["state"] in ("PENDING", "EXPECTED")
            bad.append(f"{n['context']}={n['state']}")
    failed = [b for b in bad if not b.endswith(("=QUEUED", "=IN_PROGRESS", "=PENDING", "=EXPECTED", "=WAITING"))]
    if failed:
        return "failing", bad
    return ("pending" if waiting else "green"), bad


def main():
    p = argparse.ArgumentParser()
    p.add_argument("org")
    p.add_argument("--visibility", default="public", choices=["public", "private", "all"])
    p.add_argument("--author-pattern", default="renovate")
    p.add_argument("--out", default="renovate-prs.json")
    a = p.parse_args()

    search = ["search", "prs", "--owner", a.org, "--state", "open", "--limit", "1000",
              "--json", "url,author"]
    if a.visibility != "all":
        search += ["--visibility", a.visibility]
    urls = [x["url"] for x in json.loads(gh(*search))
            if a.author_pattern in x["author"]["login"].lower()]

    records = {}
    for s in range(0, len(urls), 10):
        parts = []
        for i, url in enumerate(urls[s:s + 10], start=s):
            o, r, n = re.match(r"https://github.com/([^/]+)/([^/]+)/pull/(\d+)", url).groups()
            parts.append(f'p{i}: repository(owner:"{o}",name:"{r}"){{pullRequest(number:{n}){{{FIELDS}}}}}')
        data = json.loads(gh("api", "graphql", "-f", "query={" + "\n".join(parts) + "}"))["data"]
        records.update({k: v["pullRequest"] for k, v in data.items()})

    rows = []
    for pr in records.values():
        cls, bad = classify(pr)
        pr["class"], pr["nonPassing"] = cls, bad
        pr["headOid"] = pr["commits"]["nodes"][0]["commit"]["oid"]
        rows.append((cls, pr["url"], pr["title"], pr["mergeable"], str(pr["reviewDecision"]),
                     pr["headOid"][:9], "; ".join(bad)))
    with open(a.out, "w") as f:
        json.dump(sorted(records.values(), key=lambda x: (x["class"], x["url"])), f, indent=1)
    for row in sorted(rows):
        print("\t".join(row))


if __name__ == "__main__":
    main()
