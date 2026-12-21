# Branching Convention

This project uses trunk-based development. `main` is always production. Feature branches are short-lived, focused on a single subtask, and merged to `main` via pull request once CI passes.

---

## Branch Naming

### Format

`keyword`/`issue-number`-`short-description`

Branch names must be lowercase with no spaces. The `keyword` is always followed by a forward slash. A forward slash must always be followed by the corresponding issue number. Words in the description are separated by dashes.

### Examples

```
subtask/41-match-card-component
fix/60-standings-tiebreaker
refactor/55-cache-middleware
chore/12-sonarcloud-setup
```

---

## Keywords

`feat`: finalizes a complete feature once all corresponding subtasks are merged

`subtask`: implements a single subtask of a feature, the most common branch type

`user-story`: implements a user story from `docs/user-stories/` as a single branch; squash-merged into `main` with a `feat` commit

`fix`: fixes existing incorrect behaviour without introducing new features

`refactor`: improves or reorganizes code without changing functionality

`chore`: maintenance tasks such as dependency updates, config changes, or tooling

Other keywords include those mentioned in [Commit Convention](commit-convention.md).

---

## Workflow

All development happens on short-lived branches off `main`.

```
main -> keyword/issue-short-description -> PR -> CI passes -> squash-and-merge into main
```

Each subtask branch addresses exactly one GitHub issue. Once merged, the branch is deleted. There is no permanent development branch. `main` is the single source of truth at all times.

---

## Merging to Main

Squash-and-merge is used for all pull requests into `main`. This collapses the branch's commits into one clean commit on main, keeping the changelog readable. The squash commit message must follow the commit convention format.

Branch protection on `main` is enforced: direct pushes are not allowed and all CI checks must pass before merging. The required status checks are: Lint backend, Lint frontend, Type check frontend, Security scan, SonarCloud scan, Backend tests, Frontend tests, and Docker build and smoke test. These names match the job `name:` values in `.github/workflows/ci.yml`; renaming a job requires updating the branch protection rule.

---

## Known Deviations in History

This section records branch names that do not follow the convention above. They are **deviations to avoid** in new branches, not part of the convention. Counts are from the 88 unique branch names in the repository as of 2026-12-20. (`user-story/` and `ui/`, which also appeared in history, were adopted as keywords on 2026-12-20; `ui` is listed in the [Commit Convention](commit-convention.md).)

| Observation                                                 | Count   | Examples                                                                                       |
| ----------------------------------------------------------- | ------- | ---------------------------------------------------------------------------------------------- |
| Prefix not listed as a keyword: `infra/`, `db/`, `backend/` | 2, 1, 1 | `infra/17-monitoring-and-observabililty`, `db/19-background-jobs`, `backend/18-api-foundation` |
| No issue number after the keyword                           | 21      | `fix/invalid-local-storage`, `docs/update-readme`                                              |
| No keyword                                                  | 1       | `121-sprint-4-load-testing`                                                                    |
| Uppercase characters                                        | 1       | `refactor/136-UI-UX-improvements`                                                              |
| Two issue numbers                                           | 1       | `refactor/62/78-comments-and-bug-fixes`                                                        |

Merged branches have generally not been deleted: 88 branches other than `main` exist on the remote, nearly all from pull requests that have already been merged. Because pull requests are squash-merged, Git does not treat these branches as merged, so they have to be deleted explicitly (or by enabling automatic branch deletion in the repository settings).
