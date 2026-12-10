# Deferred Items — Phase 55

Out-of-scope discoveries found during plan 55-01 execution. Not fixed here.

| Item | Location | Reason |
|------|----------|--------|
| Untracked `__pycache__` not gitignored | `tests/gates/__pycache__/phase49_evidence.cpython-315.pyc` | Pre-existing generated artifact from a prior phase; unrelated to the re-profile work. Add `__pycache__/` to `.gitignore` in a hygiene task. |
