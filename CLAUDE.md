# showdown

Heads-up and six-max poker lab in Python: CFR solver, equity engine, push/fold, six-max exploit
trainer, leak finder, live advisor (heads-up, not wired to any screen reader). Parked since 2026-12-13
(DECISIONS 82): ask Ian before any new work. Last plan: `docs/ROADMAP.md`. Review findings: `docs/review-2026-12-07.md`.

## Run
- `py gate.py` is the definition of done: ruff, format check, pytest with an 80% coverage floor, clean and pushed tree.
  The latency test needs an otherwise idle machine (300 ms bar).
- `py gate.py --full` adds slow gate evidence (about 17 min, needs `data/external/`).
- `.venv\Scripts\showdown.exe play` serves the trainer at 127.0.0.1 (page `/trainer`).

## Rules
- Read `DECISIONS.md` before proposing anything; do not change a settled decision without a new entry.
- Model changes get a pre-registered gate (DECISIONS 11) and no tuning after results. Check a fix's spec on
  paper against the engine's numbers before registering it, and take a paper fail to Ian.
- Bugs: write a failing test first, then fix.
- The live assistant is for friendly practice games only: suggest-only, disclosed, never a real-money
  site, never ClubWPT (DECISIONS 9, 13, 29).
- Commit only Showdown paths; never force-push. Real hand histories and drill logs stay gitignored.
