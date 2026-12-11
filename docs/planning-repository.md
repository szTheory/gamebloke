# Planning repository

Planning artifacts live in a **private** repository and are mounted at
`.planning/` as a git submodule. The public repository carries only the gitlink
(the recorded planning revision) and `.gitmodules`; no planning prose is
committed to the public repository.

## What lives where

| Location | Contents | Visibility |
| --- | --- | --- |
| Public repo (everything except `.planning/`) | Code, tests, published evidence, release assets | Public |
| `.planning/` submodule | GSD state, roadmaps, research, phase records, session logs | Private |
| `.planning/local/` | Library inventory, captures, machine notes, anything owner-specific | Private, gitignored |

Rule: if a note is about the owner's library, machine, saves, or raw captures,
it goes in `.planning/local/` or outside the repository — never in a tracked
file of either repository.

## Setup (owner)

```sh
scripts/setup-planning.sh
```

This initializes the submodule (needs access to the private repository),
creates `.planning/local/`, and installs two hooks:

- **pre-commit** — commits pending `.planning` changes inside the submodule and
  stages the updated gitlink, so every public commit records the planning
  revision it was made with.
- **pre-push** — pushes the planning submodule first; a parent push fails
  rather than publish a gitlink whose planning commit is not on the remote.

A public clone without access runs the same script; it reports that the
submodule is unavailable and still installs the hooks, which then do nothing.

## Working with GSD

GSD reads and writes `.planning/` as an ordinary directory, so the workflows are
unchanged. Two GSD behaviors are configured around the submodule:

- `.planning/config.json` sets `"commit_docs": false`. GSD then reports
  planning commits as skipped (`skipped_commit_docs_false`) instead of trying
  to `git add .planning/...`, which git refuses inside a submodule. The
  pre-commit hook performs the actual planning commit.
- Code commits are unaffected: GSD's executor stages and commits code with
  plain `git`.

Run `scripts/planning-sync.sh` when only planning changed and no parent commit
follows (for example at the end of a planning-only session). It commits inside
the submodule and stages the gitlink; the next commit publishes it.

## What breaks, and the trade-offs

- **`git add .planning/<file>` fails** in the parent repository
  (`Pathspec ... is in submodule`). Use the sync script or commit inside
  `.planning`.
- **`gsd_run query commit` skips all commits while `commit_docs` is false**,
  including the rare workflow that commits non-planning files through that
  command (`code-review-fix`, `validate-phase`). Commit those with plain `git`
  instead.
- **Public clones lack `.planning`** unless the owner grants access; the code
  repository builds, tests, and releases without it. CI never fetches the
  submodule.
- **CI no longer scans planning prose.** The hygiene gate only sees public
  tracked files. The change classifier treats a bare `.planning` gitlink bump
  as planning-only, so pointer updates skip the heavy lanes.
- **Existing public history still contains the old planning files.** History is
  not rewritten; this change stops future planning content from being published.
- **The private repository name is public** in `.gitmodules`; its contents are
  not.
- **Worktrees** created by GSD do not populate `.planning`; GSD resolves
  planning paths against the main workspace, so this is expected.

## Recovery

If `.planning` is missing or empty:

```sh
git submodule update --init .planning
```

If the gitlink points at a revision you do not have, fetch in the submodule:

```sh
git -C .planning fetch origin
git -C .planning checkout <revision>
```
