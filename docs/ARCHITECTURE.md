# Architecture

One page. For why a choice was made, see [`../DECISIONS.md`](../DECISIONS.md); for what was
measured, [`../GATES.md`](../GATES.md).

## The layers

1. **Games and solver** (`games/`, `cfr/`). A small game interface (Kuhn, Leduc, heads-up push/fold)
   and a CFR/CFR+ solver with best response and exploitability. Checked against OpenSpiel (Gates A, B).
2. **Equity** (`equity/`). Cards and the 169 hand classes, exact and Monte Carlo equity, multiway pots,
   and the exact 169x169 preflop matrix that is the push/fold payoff table (Gate C).
3. **Push/fold** (`pushfold.py`, `data/pushfold.json`). The solved game at 1 to 20 bb, charts, and
   typed-opponent exploits (Gate D).
4. **Six-max engine** (`sixmax.py`, `data/sixmax_*.json`). Preflop EVs for unopened, limped and
   facing-an-open spots at 100 bb against assumed player types. An EV calculator, not a solver.
5. **Trainer and leak finder** (`sixmax_drill.py`, `sixmax_review.py`, `lessons.py`, `history.py`).
   The drill deals a spot, grades the answer on the Best-to-Blunder scale and explains it; the
   review grades a player's hands from a PokerStars export and ranks leaks; `history.py` summarises
   the drill logs in `data/drills`.
6. **Hand histories** (`hh/`). pokerkit replay, stats, all-in EV, push/fold grading (Gate F).
7. **Play server** (`bot/`). Stdlib HTTP on 127.0.0.1 with a Host allowlist and a per-launch token on
   every POST. Pages: `/` (push/fold, Leduc) and `/trainer` (drills, Review tab, history).
8. **Live advisor** (`live/`, `postflop/`, `bridges/postflop/`). Heads-up only: a hand tracker rebuilds the
   hand from frames, the advisor gives push/fold or model-based preflop advice and solves the turn and
   river through a Rust solver bridge. Suggest-only, for friendly disclosed games. No screen reader.

## Data flow of one trainer drill

`/api/session` creates a `SixmaxSession` (filters, seed) -> `/api/hand` deals a spot from the six-max
engine -> the page shows seats, types and actions -> `/api/act` grades the action against the engine's
EVs, writes one line to `data/drills/*.jsonl`, and queues a miss to repeat -> `/api/history` reads all
logs for the "All sessions" panel.

## How work is checked

- `py gate.py` is the definition of done: ruff, format check, pytest with an 80% coverage floor, and a
  clean, pushed tree. `--full` adds the slow gate-evidence tests.
- A model change gets a pre-registered gate before the code (DECISIONS 11); no tuning after results.
- CI runs ruff and the fast suite on every push (`.github/workflows/ci.yml`).
