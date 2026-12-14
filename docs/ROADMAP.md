# Showdown roadmap, 2026-12-07

**Parked 2026-12-13 (DECISIONS 82).** Nothing below starts again unless Ian reopens Showdown.

Showdown is reopened on purpose (Ian, 2026-12-07); the park in DECISIONS 65 is lifted once he ticks the
logging item. Findings referenced by number are in [`review-2026-12-07.md`](review-2026-12-07.md).
Hours are focused work. Nothing here starts until Ian picks.

## Status, 2026-12-07 (end of the first session)

Done and pushed (latest 2ae8bfb): Goal 1 steps 2 to 5 and 8 (bug fixes with tests, CI file, README,
ARCHITECTURE.md, repo CLAUDE.md); Goal 3 steps 2 to 5 (keyboard shortcuts, all-sessions history, spaced
repetition, "Drill this leak"); Goal 2 step 2 (live-path fixes).

Also done (f3f0b49): Goal 2 step 1, the `/live` page (`bot/static/live.html`, `/api/advise`). Full suite
594 passed, latency 213 ms. The latency test only failed while ClubWPT Gold was open and loading the machine;
showdown must not run while that client is open (DECISIONS 13).

Also done (a52b24d): Goal 2 step 3 in part, a six-max preflop section on `/live` (unopened, limped or facing an
open, against player types, from the six-max engine; postflop multiway is still not covered), and review finding 6
(the PokerStars parser now reads hand by hand; slow gates W and W2 pass).

Also done (11d04cb, 2026-12-08): Goal 3 step 7 (CSV export; dark mode and a mobile layout already existed) and
Goal 2 step 3 postflop part, approximate multiway advice on `/live` under the DECISIONS 67 gate (tracker unchanged).
CI is green on GitHub (7 solver/display tests are skipped there). Review findings 14 to 19 are closed.

Blocked: Goal 3 step 6, postflop drills. The Rust solver bridge is now built (the toolchain was installed, just not
on PATH: `$env:USERPROFILE\.cargoin`), but there is no solved flop library (`data/library`, DECISIONS 40) and one
flop takes over 10 minutes on battery. `showdown postflop library build` refuses to run off AC power, so it needs the
laptop plugged in and ClubWPT Gold closed, then hours of solving; Ian's call.

Also done (2026-12-09): Goal 2 step 4 in part (a plain "why" line on `/live`) and Goal 3 step 6 in code
(postflop drills, DECISIONS 68), tested on a fake library; real flops need the overnight build.

Also done (2026-12-09): the ClubWPT trainer's first step, a table `Format` for the six-max engine (`CLUBWPT8`, 50 or
100 straddles) and the pool profile (`data/clubwpt_pool.json`). Gate CW (DECISIONS 70): bars (a), (b), (c), (e) and
(f) pass, bar (d) fails. The players behind don't defend wider for 3.3 straddles of dead money, so the engine opens
almost every hand from LJ to CO. Ian chose a fix: Gate CW2 (DECISIONS 71) scaled every defence share by the price
(r = 1.57). Bars 1, 2 and 4 pass and bars 3 and 5 fail: the BTN opens about 10%, UTG about 7%, and AA flats an open in 8
of 81 spots at 50 deep and 13 at 100. A second try, Gate CW3 (DECISIONS 72, the table's fold share scaled by
0.714), passes the plausible widths (UTG 11%, BTN 45%) but fails bar 3: AA flats an open in 4 and 15 of 81 spots,
and the BTN opens a little less than the CO. The limit is documented in `docs/plan-clubwpt-trainer.md`; the study
tools (page choice, sheet, warm-up) are not built. The last try, a squeeze fix (DECISIONS 73), failed on paper
(72o flats opens once squeezers fold to a jam). Ian chose to stop: the limit is the result.

Also done (2026-12-09 to 12-12): Goal 2 step 4, the reasoning panel and hand log (DECISIONS 74); Goal 2
step 3's last part, the tracker for 3 to 6 handed hands (DECISIONS 77, Gate T2 PASS); and the first real
postflop drills. The SRP100 library has 3 of 1,755 flops (14 to 20 minutes each on AC), so Gate L's 100
flops need many more nights. Review findings 9 and 10 are closed (2026-12-09, DECISIONS 76): their repros
showed no answer change, so they needed no gate.

Also done (2026-12-12): Goal 1 step 6, fresh stills of `/live`, a postflop drill and the Review tab, and a
30-second recording (`docs/img/demo.mp4`), linked from the README.

Not started: Goal 1 step 7 (the site write-up: the site is parked and it needs Ian's OK); Goal 3 step 1
(Ian's try-out).

## Goal 1: impressive and reliable (about 14 h)

1. Make `py gate.py` green: rerun the latency test on an idle machine; bisect if it still fails (1 h).
2. Fix the review's real bugs, each reproduced first with a failing test: antes in all-in detection (1),
   Content-Length guard (4), session cap (3), parse-stops-after-bad-hand (6), chart rounding (7),
   live pot-type warning (2), NoSolve escape (11) (3 h).
3. Remove the personal path in `docs/plan-phases-4-7.md`; delete the two dead functions (0.5 h).
4. Add CI (GitHub Actions running ruff and the fast suite; slow gates stay local) (1 h).
5. README rewrite in Ian's voice: lead with the trainer, a screenshot and a short GIF of a drill, current
   gate table, fixed layout block, limits, "friendly games only" note. Add a one-page ARCHITECTURE.md
   so DECISIONS (246 KB) is reference, not the entry point (3 h).
6. Screenshots and a 30 s demo recording of `/trainer` and the Review tab (1.5 h).
7. Optional: update the portfolio case study (draft exists in `~/projects/site`, branch
   `claude/showdown-trainer-copy`) (1 h, Ian's OK needed).
8. Add a CLAUDE.md for the repo: how to run, the gate, the pre-registration rules (0.5 h).

Open questions: is a CI badge wanted on a public repo; keep `.claude/launch.json` tracked?

## Goal 2: real-time assistant for friendly practice games (about 20 to 30 h; Ian decides how far)

For friendly practice games only: play money or a disclosed game, every player knows, suggest-only, never
automated clicks, never a real-money site, never ClubWPT (DECISIONS 9, 13, 29; SCOPE A6). The README's
"Not this" section must be reworded to match.

What exists: a hand tracker, replayed state and legal actions, heads-up push/fold and model charts,
turn and river solves through the Rust bridge (6 s and 3 s timeouts), a flop equity heuristic, a JSONL
hand log. What is missing: any input path (`live/reader.py` was never built) and anything beyond
heads-up. The advisor latency also needs the Goal 1 step 1 answer.

Ordered plan:
1. Manual-entry input, no screen reading: a `/live` page where Ian taps hole cards, board, and each
   action as it happens, and gets action, size and reasoning back. Reuses the tracker and advisor. (6 h)
2. Fix the live path's gaps first: pot-type warning shown, NoSolve fallback, retry of timed-out
   solves, tolerate a bad frame (review 2, 11 to 13) (2 h).
3. Multiway and six-max: route 3+ players through the six-max EV engine for preflop, equity
   heuristic postflop, with a visible "approximate" label. The tracker's heads-up-only gate
   (`live/tracker.py:73`) is the blocker. (8 h)
4. Reasoning panel: why this action (equity, pot odds, range assumption, player type), plus the hand
   log feeding the Review tab afterwards. (4 h)
5. Optional later: screen reader for a Poker Now window (spike S1, 8 to 12 h, fragile, terms of service
   issue noted in DECISIONS 29). Not recommended before step 1 is used for a few real sessions.

Honest feasibility: preflop advice is solid; postflop beyond turn and river is a heuristic, and
multiway is approximate. It is a study-quality assistant, not a solver at the table.

Open questions: which site or app do the friends use (Poker Now, in person, a self-hosted table);
heads-up only or full ring; is manual entry fast enough at the table, or is screen reading required?

## Goal 3: training mode with a full UI (about 16 h)

Today: `/trainer` has seat, limper, ante and type filters, a drill, Best-to-Blunder grading with a
"why", a misses-by-spot summary and a Review tab. Missing (from the review): keyboard shortcuts,
per-drill history, streaks, resuming past sessions, filtering by leak, spaced repetition of missed spots,
export, and the never-done own-hands try-out.

Ordered plan:
1. Try-out first: Ian does the 50 drills and 5 hands per top leak from his own export, and notes what
   felt off. This decides the rest. (Ian's time, about 1.5 h)
2. Keyboard shortcuts and a cleaner drill layout (call, raise, fold, next) (2 h).
3. Persisted progress: store drill results per player (local file under `data/drills`), show history and
   accuracy by spot and by leak over time (4 h).
4. Spaced repetition: missed spots come back more often until answered right twice (3 h).
5. Leaks page: ranked leaks from Review with the lesson card, a "drill this leak" button that
   filters drills to it (4 h).
6. Postflop drills from the existing postflop library, heads-up flops first (6 h, optional).
7. Polish: mobile layout, dark mode follows system, export results to CSV (1.5 h).

Open questions: what to measure as "improving" (accuracy, EV lost per drill); are postflop drills worth it
before the live assistant exists; what counts as done for step 1.

## Order and totals

Goal 1 steps 1 to 4 first (about 5.5 h), then Goal 3 steps 1 to 5 (the try-out shows what is useful),
then Goal 1 steps 5 to 8, then Goal 2 step 1 to 2 as a test of how useful live advice is. Total for
everything marked required: about 40 h; with optional items about 55 h.

Rules kept: reproduce before fixing, no tuning after results (DECISIONS 11), a pre-registered gate for
each model change, commit only Showdown paths, no force-push.

## Future options (Ian, 2026-12-09; ideas, not tasks)

- Use Showdown to improve Ian's own play and make money. The first step is the ClubWPT preflop trainer
  (`docs/plan-clubwpt-trainer.md`), which is study-only away from the table (DECISIONS 69).
- Publish a paid online trainer: each user enters their own game parameters (stakes, straddle, antes, table size,
  stacks, the pool they face) and gets drills fitted to their situation, with an LLM explaining spots and a
  text-to-speech layer.

Nothing here is started. Each needs its own plan and DECISIONS entry first.
