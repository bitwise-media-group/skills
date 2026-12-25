# Renovate sweep reference

Depth for the `workflow-renovate-sweep` skill: why the rules are what they are, the failure causes seen so far, the
brief to hand subagents, and API details.

## Why signed pushes and a second approver

Org rulesets commonly combine:

| Rule                                                   | Consequence for the sweep                                            |
| ------------------------------------------------------ | -------------------------------------------------------------------- |
| `required_signatures` on the default branch            | Commits must be signed, or a fast-forward merge is refused.          |
| `require_last_push_approval`                           | The account that pushed last cannot be the approver.                 |
| `dismiss_stale_reviews_on_push`                        | Approve **after** the final push, never before.                      |
| Branch-creation/update rules with `renovate/**` exempt | You may push to Renovate branches but not create arbitrary branches. |

`push-signed-commit.py` uses GraphQL `createCommitOnBranch`: GitHub signs the commit (web-flow key), the active account
is its author, and `expectedHeadOid` makes the push fail rather than clobber a concurrent Renovate rebase. Hence: push
as the active account, approve as the admin account.

A Contents-API write (`PUT /repos/.../contents/...`) with an OAuth token is **not** signed — do not use it for this.

## Migrations

A migration rule names a match, an edit, and optionally an issue:

```text
match:  PR title contains "update bitwise-media-group/github-workflows action to v9"
edit:   delete .github/workflows/merge-notice.yaml and .github/workflows/add-to-project.yaml
        (whichever exist on the PR head)
issue:  link the repo's issue titled exactly "Remove the merge-notice workflow" with "Closes #N"
```

Worked example (github-workflows v9, December 2026):

- v9's release notes said to delete `merge-notice.yaml` and copy a PR template into each repo. The template was **not**
  copied: the org `.github` repo already supplied a richer default template that a per-repo file would have replaced.
  Read release notes against the org's actual defaults.
- The settings repo's workflow fan-out directory was already empty, so nothing would re-add the deleted callers. Check
  that before deleting synced files.
- Other `pull_request_target` workflows (`pr-validate*.yaml`) and doc references were reported as follow-ups, not
  changed — the rule did not name them.
- Find issues with REST search so a GraphQL burst limit doesn't stall you:
  `gh api -X GET search/issues -f q='repo:<o>/<r> is:issue in:title "<title>"'` and keep only exact title matches.
  ff-merge-style bots close `Closes #N` issues on merge even though GitHub's own auto-close does not fire for
  fast-forwards.

## Failure playbook

Always check first: is the failing run recent? Is the default branch green _today_? A months-old red run may only need a
rebase; a default branch untouched since before new advisories published will fail the same way.

| Symptom                                                               | Likely cause                                                                                                            | Fix                                                                                                                                         |
| --------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `govulncheck` exit 3 in `go-lint`, on many PRs and the default branch | New advisories in the Go standard library or `golang.org/x/*`                                                           | Bump Go to the patched release (mise pin + lock) and the `x/` module; `go mod tidy` in **every** module (`e2e/` with `replace => ../` too). |
| shellcheck SC2337 after a toolchain bump                              | `cmd \| grep -q` races under `pipefail`                                                                                 | `grep -q -- "$pat" <<<"$text"`.                                                                                                             |
| `renovate/artifacts` failing on lock maintenance                      | `mise lock --bump` refused a release without provenance because the attested one was younger than `minimum_release_age` | Wait it out, then tick the rebase box; Renovate's retry succeeds. Do **not** add trust exclusions.                                          |
| `renovate/artifacts` + `validate` on chart bumps                      | New version outside the manifest's `versionConstraint` (deliberate review gate)                                         | **Stop — user decision.** Raising the bound is a platform upgrade. Suggest Renovate `allowedVersions`.                                      |
| kubeconform "failed downloading schema … giving up after 3 attempts"  | Transient network failure                                                                                               | Re-run the job (`gh api -X POST repos/<o>/<r>/actions/jobs/<id>/rerun`).                                                                    |
| `renovate / renovate` CANCELLED                                       | Superseded by a newer run (concurrency group)                                                                           | Re-run; not a code failure.                                                                                                                 |
| `mise install` building a tool from source (`readline.h` not found)   | Plugin compiles a version the runner lacks headers for                                                                  | Switch backend (for example `http:` source + `make posix`) or a prebuilt; keep deliberate version pins.                                     |
| Binary "Permission denied" (exit 127) after `mise install`            | Release archive stores the binary without the exec bit                                                                  | A post-install `chmod +x` on that tool's pin.                                                                                               |
| `markdown/no-html` errors after a lint-tool swap                      | Stricter default rule; docs use HTML on purpose                                                                         | Repo-level config extending the house config, allowing only the elements used.                                                              |
| Tests fail at setup after lock maintenance (`has no attribute …`)     | A transitive dependency's major removed an API a test harness patches                                                   | Constrain it (`[tool.uv] constraint-dependencies = ["pkg<N"]`) with a removal note.                                                         |
| Resolver mass-downgrade (`uv` backtracks years) on a security bump    | An exact pin chain (harness → framework → package) can't take the new version yet                                       | **Blocked upstream** — don't merge; rebase when the harness releases.                                                                       |
| Compile errors after a Kubernetes minor bump                          | controller-runtime / helm not yet released against it (`structured-merge-diff` v6 vs v7)                                | **Blocked upstream** — never pin unreleased commits; bump together when released.                                                           |
| grype High CVEs in a Dockerfile **build stage** image                 | No clean upstream image exists                                                                                          | **Stop — user decision** (rebase the stage, change the threshold, scan only the final image, or wait).                                      |
| CONFLICTING, or Xcode Cloud "conflict with the target branch"         | Stale branch                                                                                                            | Renovate rebase box; then re-check (generated files such as `.xcscheme` may drift).                                                         |
| PR still edits a lockfile the default branch no longer has            | Stale against a package-manager migration                                                                               | Renovate rebase box.                                                                                                                        |
| "lock prevents review"                                                | Archived repository                                                                                                     | Report; can't be reviewed unless unarchived.                                                                                                |

Note superseded PRs (an older major bump when a newer one exists or a hand-made PR covers it) and recommend closing them
— do not close them yourself.

## Subagent brief

When fanning out, give every agent the same written brief (save it to a file and point each prompt at it), plus its own
PR list, the failing job ids, and what you already know. The brief must state:

1. **Push** only with `push-signed-commit.py`, passing the branch's current head oid; after each push
   `git fetch && git reset --hard origin/<branch>`; Conventional Commits with the sign-off trailer.
2. **Approve** only after all checks on the latest head pass, with the admin account command from step 6; never print
   the token. If the approval is refused by policy, stop and report the command.
3. Never merge, close, force-push, touch the default branch, comment, or open PRs/issues.
4. Work in fresh clones under a scratch directory, never in the user's checkouts.
5. Reproduce with the repo's own toolchain (`mise trust && mise install && mise run lint`/`test`).
6. Don't undo the bump; don't weaken gates; stale PRs → Renovate rebase box; shared fix → each PR.
7. Poll CI every ≥ 2 minutes; prefer REST when GraphQL reports a rate limit.
8. Timebox (~25 minutes a PR) and write a JSON result per PR:
   `{pr, title, failure, root_cause, action, commits[], final_checks, approved, approved_by, notes}`.

Subagents' reports are their claims: verify final PR state yourself before reporting.

## API notes

- **Batch GraphQL in chunks of ~10 PRs** — larger aliased queries return HTTP 502.
- **Secondary (burst) limits** hit before the hourly quota when several agents poll at once; GraphQL then fails with
  "rate limit exceeded" while `rate_limit` still shows quota. Switch to REST (`/commits/<sha>/check-runs`,
  `/commits/<sha>/status`, `/pulls/<n>`) and slow down.
- Read logs with `gh api --allow-escape-sequences repos/<o>/<r>/actions/jobs/<id>/logs` and strip ANSI codes;
  `gh run view --log-failed` needs the run id, not the job URL.
- In zsh, quote API paths containing `?` (`'repos/.../contents/x?ref=v1'`) — unquoted they glob.
- `gh search prs --owner <org> --state open --visibility public --json url,author` finds the PRs; Renovate's login
  varies by installation (`renovate[bot]`, `<org>-renovate[bot]`).
- Renovate's PR body is regenerated on later runs, but it stops managing a branch once someone else pushes to it;
  re-check `Closes #N` links before reporting.
