# showdown

A poker lab in Python. It started as a heads-up push/fold solver and grew into a
six-max preflop trainer and leak finder that runs in a local browser page.

- **The trainer** (`showdown play`, page `/trainer`) deals six-max preflop spots against
  player types (Nit, TAG, LAG, Maniac, Calling station and others), grades each answer from
  Best to Blunder by EV lost, and explains why. Keys 1 to 9 pick an action. Missed spots
  come back three drills later, and a history shows accuracy by day and by spot.
- **The leak finder** reads a PokerStars export, grades a player's preflop decisions, lists
  recurring leaks with lesson cards, and a button drills any leak.
- **The base underneath:** a CFR solver proven on Kuhn and Leduc against OpenSpiel, an exact
  equity engine, and heads-up push/fold solutions at every depth from 1 to 20 bb.

![A drill, its graded answer, and the /live page, in six frames](docs/img/demo.gif)

A [30-second recording](docs/img/demo.mp4) shows two drills, a postflop drill, `/live` and the Review tab.

![The trainer after a drill: seats and player types, the graded answer, EVs for every action, and the session summary](docs/img/trainer.png)

Postflop drills come from solved flops and are graded by how often the solver makes your play.

![A postflop drill from a solved flop, graded by the solver's frequencies](docs/img/postflop.png)

`showdown play` also serves `/live`: type a heads-up spot, get the advisor's action and reasoning.
It is suggest-only and for friendly practice games. Each suggestion is logged, and the Review tab
lists them next to the leak finder.

![The /live page suggesting a jam with AKo at 10 bb, with its reasoning](docs/img/live.png)

![The Review tab: the leak finder's report on a test export, and the live log](docs/img/review.png)

The six-max engine is an EV calculator against assumed opponents, not a solver. What it can
and cannot be trusted for is in [`docs/sixmax-preflop.md`](docs/sixmax-preflop.md).

- **A CFR solver.** It was proven on Kuhn and Leduc against OpenSpiel, then used
  to solve push/fold at every depth.
- **An equity engine.** It includes an exact 169×169 preflop all-in matrix,
  which is the push/fold game's payoff table.
- **A push/fold trainer and a Leduc bot.** Both play in a local browser page.
  The trainer grades every decision in big blinds lost against Nash.
- **A hand-history analyzer.** It reports the usual stats and all-in
  EV-adjusted results, and grades short heads-up hands against the solved
  strategy.

**Status: active.** The table shows the first seven gates; [`GATES.md`](GATES.md) records
every later one, including the six-max trainer's, and the ones that failed (Gate Z2's third
bar is kept as a documented limit, DECISIONS 64). Every number below comes from GATES.md,
which records each measurement against a bar set before the code existed (SCOPE,
DECISIONS 11). What is planned is in [`docs/ROADMAP.md`](docs/ROADMAP.md).

| Gate | What is checked against an outside answer | Headline result |
|---|---|---|
| A: Kuhn | the known equilibrium family; OpenSpiel's exploitability | exploitability 8.7e-5 after 1,000 CFR+ iterations; game value within 3.6e-7 of −1/18 |
| B: Leduc | OpenSpiel's `CFRPlusSolver` | **bit-identical** policies at every iteration; 3.6× to 11.5× faster than OpenSpiel's Python |
| C: equity | phevaluator; pokerkit | 100,000 of 100,000 showdowns agree; 20 of 20 exact enumerations identical; Monte Carlo calibrated (189 of 200 within 2 SE) |
| D: push/fold | HoldemResources' published heads-up equilibrium | exploitability ≤ 3.6e-6 bb at all 20 depths; 100% agreement in all 40 pre-registered comparisons |
| E: bot and engine | pokerkit's NLHE state machine | 20,000 bot-vs-bot hands land at z = +0.19 against the solver's value; 20 scripted hands of each game over HTTP |
| F: analyzer | a hand-counted fixture; the phh-dataset | 945 of 945 stat values exact; 17 all-in EVs within 1e-6 bb; 10,000 of 10,000 Pluribus hands parse |
| G: live advisor V1 | hand-counted equities; the push/fold solution | 43 of 43 spots; river and turn equity exact; flop within 3 SE; 95th-percentile 65–70 ms (bar 300 ms) |

Beyond the gates:
- The exact matrix equals an independent exact table (b-inary/poker-cfr) to
  the integer in every cell.
- HoldemResources' strategies, scored on our exact game, have exploitability of
  at most 1.0e-6 bb. So their equilibrium is also an equilibrium of ours.

## Try it

```powershell
showdown solve kuhn --iterations 1000          # the near-Nash strategy, with exploitability
showdown solve leduc --iterations 1000 --every 250
showdown equity AsKs QhQd --board Ts9s2dJc     # exact: 13 of 44 rivers win
showdown equity "TT+,AK" "22-99"                # Monte Carlo, with a standard error
showdown matrix show AKs QQ                     # exact, from data/preflop_169_exact.npz
showdown pushfold chart 10                      # SB jam and BB call charts at 10 bb
showdown play                                   # push/fold, Leduc and /trainer (six-max drills, Review tab), 127.0.0.1 only
showdown analyze path/to/hands                  # PHH files, or PokerStars .txt exports
showdown advise --hero AsKd --seat sb --stack 10   # live advisor V1: push/fold preflop, equity helper postflop
showdown sixmax BTN A5s --limpers 2 --ante 0.5 --profile loose-passive   # six-max spot: ranges, EVs, tier
showdown sixmax BTN KJo --limpers 1 --limpers-type station --table-type nit   # against player types
showdown sixmax drill --count 20                # practice spots against player types, Best to Blunder
showdown sixmax review path/to/hands --player NAME   # completed six-max hands, graded by spot
showdown pushfold exploit 10 --villain-type lag --hero bb   # tournament-style push/fold, no ICM
```

**The product is now an exploit trainer and a leak finder** (DECISIONS 59; roadmap in
[`docs/plan-sixmax-trainer.md`](docs/plan-sixmax-trainer.md)). It is study only: nothing
runs during a hand.

`showdown sixmax` is a study tool for six-max cash spots at 100 bb: unopened
pots and pots with 1 to 3 limpers, with or without a 0.5 bb ante from every
player. It is an EV calculator against assumed opponents, not a solver. The
opponents are player types (Nit, TAG, LAG, Maniac, Weak-tight rec, Calling
station, standard), one for the limpers and one for the table, fitted to 2009
online hands ([`docs/sixmax-types.md`](docs/sixmax-types.md), DECISIONS 60).
`showdown sixmax drill` deals practice spots from it, asks for the action and its
size, and grades it on GTO Wizard's scale (Best, Correct, Inaccuracy, Wrong,
Blunder) by EV lost as a % of the pot, with a "why" from the engine's numbers.
An answer that wins somewhere in the engine's assumption band is never below
Correct. `showdown sixmax review` is the leak finder: it grades a player's first
preflop decision in completed six-handed hands (unopened, limped or facing one
open), against each opponent's type as read from the file, and lists recurring
leaks with lesson cards (DECISIONS 63, Gate W2; `--kind-only` for DECISIONS 58's
review). The same runs in `showdown play`'s Review tab on a PokerStars export.
[`docs/sixmax-preflop.md`](docs/sixmax-preflop.md) says what it can and cannot be
trusted for (DECISIONS 53, 54 and 57, Gates M, M2 and M4).

`showdown analyze` prints, per player:
- VPIP, PFR, 3-bet, WTSD and W$SD;
- bb/100, raw and all-in EV-adjusted;
- push/fold grades for heads-up hands at 20 bb effective or less.

The exact definitions are in DECISIONS 25 to 27.

## Start here

0. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): one page on how the layers fit.

1. [`SCOPE.md`](SCOPE.md): what is in and out, the borrow-vs-build table, the
   pre-registered gates, the phases, the open questions and the amendments
   log.
2. [`DECISIONS.md`](DECISIONS.md): 66 numbered, settled decisions. Read them
   before proposing anything they rule out.
3. [`GATES.md`](GATES.md): every gate's measured numbers against its bar, and
   the commands that reproduce them.
4. [`docs/`](docs/): how each stretch was planned:
   - `plan-phases-1-3.md` and `plan-phases-4-7.md`, the latter holding Ian's
     answers that bound the autonomous run;
   - `gate-d-reference.md`, on the push/fold reference and how to fetch the
     reference data;
   - `design-review-phases-5-6.md`, the pokerkit facts the bot and analyzer
     rely on.
5. [`spikes/`](spikes/): one-off checks with their outputs. They cover the
   dependency spike, the reference data, and the Gate D report.

## Setup (Windows, Python 3.12)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
py gate.py
```

`gate.py` is the definition of done. It runs:

- ruff check and ruff format --check;
- pytest, with an 80% coverage floor;
- a check that the tree is clean and HEAD is pushed.

It uses `.venv` automatically. `py gate.py --full` adds the slow gate-evidence
tests (about 17 minutes on an idle 16-core machine). They include:
- OpenSpiel's 200-iteration Leduc run;
- exact preflop enumerations;
- a 10 bb push/fold re-solve;
- 20,000 simulated hands;
- the Pluribus run.

The slow suite needs the reference data in `data/external/`. See below.

## Layout

```
src/showdown/
  games/       game interface; Kuhn, Leduc, push/fold
  cfr/         compiled tree, CFR and CFR+, best response, exploitability
  equity/      cards and classes, ranges, exact, Monte Carlo, 169x169 matrix, multiway pots
  pushfold.py  push/fold solve, charts, closed forms, Gate D comparison
  sixmax.py    six-max preflop spots against assumed profiles (DECISIONS 53)
  sixmax_drill.py, sixmax_review.py   the drill and the leak finder
  history.py   progress across trainer sessions, from the drill logs in data/drills
  lessons.py   the lesson cards the trainer and the leak finder show
  preflop_model.py, preflop_fit.py   the heads-up preflop model for the live advisor
  postflop/    postflop spots and the Rust solver bridge's Python side
  live/        heads-up advisor: hand tracker, push/fold and turn/river advice, overlay
  engine/      pokerkit adapter: one heads-up push/fold hand
  bot/         strategies and grading, play sessions, the 127.0.0.1 server and pages
  hh/          replay through pokerkit, stats, all-in EV, push/fold grading
  cli.py       showdown solve | equity | matrix | pushfold | play | analyze | sixmax | advise
bridges/postflop/   Rust bridge to an AGPL postflop solver (own license, see its README)
spikes/        one-off checks with their outputs
docs/          plans, the review (docs/review-2026-12-07.md) and the roadmap
data/preflop_169.npz         Monte Carlo matrix, Gate C evidence (DECISIONS 18)
data/preflop_169_exact.npz   exact matrix, the push/fold payoffs (DECISIONS 21)
data/pushfold.json           push/fold solutions at 1 to 20 bb (DECISIONS 22)
data/leduc_cfr_plus.json     the Leduc bot's strategy (CFR+, 1,000 iterations)
data/external/               third-party reference data, gitignored (DECISIONS 20, 25)
tests/fixtures/hh/           the Gate F fixture: 34 hands and their hand-counted stats
```

## Borrowed code

| Library | Version | License | Used for |
|---|---|---|---|
| [pokerkit](https://github.com/uoftcprg/pokerkit) | 0.7.7 | MIT | NLHE state machine, hand-history parsing |
| [eval7](https://github.com/JulianAndrews/pyeval7) | 0.1.11 | MIT | `evaluate` only (DECISIONS 5) |
| [OpenSpiel](https://github.com/google-deepmind/open_spiel) | 2.0.2 | Apache-2.0 | test oracle, dev only |
| [phevaluator](https://github.com/HenryRLee/PokerHandEvaluator) | 0.6.0 | Apache-2.0 | test oracle, dev only |

No library source is copied into this repo. Everything comes in through pip at
the versions pinned in `pyproject.toml`. The play page uses only the Python
standard library and plain HTML and JS, and it loads nothing from the network.

**Built here:**
- the game interface and all three games;
- CFR, CFR+ and best response;
- every equity calculation, both matrices included;
- the push/fold solve and its charts;
- the bots, the trainer and the play server;
- the replay, stats, all-in EV and grading in the analyzer.

## Reference data (downloaded, never committed)

Three data sets are used only as outside answers in tests and spikes. They
live in the gitignored `data/external/`, pinned by SHA-256 (DECISIONS 20 and
25). The fetch commands are in
[`docs/gate-d-reference.md`](docs/gate-d-reference.md). `py gate.py --full`
fails without them; it never skips.

| Source | License | Used for |
|---|---|---|
| [HoldemResources.net](https://www.holdemresources.net/hune) heads-up push/fold raw data | none stated | Gate D reference |
| [b-inary/poker-cfr](https://github.com/b-inary/poker-cfr) exact preflop equity table | BSD-2-Clause | checks every cell of the exact matrix |
| [phh-dataset](https://github.com/uoftcprg/phh-dataset) Pluribus hands (10,000, commit e47fbd5) | MIT | Gate F parse rate; Done 4 |
| [PokerStrategy.com](https://www.pokerstrategy.com/strategy/bss/no-limit-6-max-preflop-ranges/) six-max opening ranges (5 lesson pages) | none stated | Gate M bar 3 |

## Known limits

- **Push/fold is class-level.** Hands are grouped into the 169 classes. Every
  combo in a class plays, and is graded, like the class. Card removal is
  counted exactly between classes.
- **Push/fold covers one game only.** That is jam-or-fold for the small blind
  and call-or-fold for the big blind, with no ante and chip EV. There are no
  limps, min-raises, antes or ICM.
- **Solutions exist at integer depths only.** A real hand at 7.3 bb is graded
  against the 7 bb solution, and the depth used is printed.
- **Some all-in EV is estimated.** It is exact whenever two board cards or
  fewer are to come, and for any heads-up all-in. Multiway preflop all-ins use
  seeded Monte Carlo (20,000 runouts by default), and the standard error is
  printed.
- **Heads-up preflop all-ins are slow to adjust.** Each one is enumerated
  exactly, which takes a few seconds. The 10,000 Pluribus hands take about 100
  s.
- **PokerStars parsing has pokerkit's limits.** Only no-limit hold'em. Antes
  and rake are not parsed. Opponents' cards are known only when shown.
- **A hand counts as parsed only if its replay reconciles.** The replayed
  stacks must equal the recorded finishing stacks, and failures are counted
  and printed. Odd-chip chops (8 of the 10,000 Pluribus hands) are flagged
  rather than failed.
- **The Pluribus hands are not gradable.** They are 6-max at 100 bb, so no
  hand fits the push/fold game.
- **The play page is limited.** It serves 127.0.0.1 only and keeps sessions in
  memory. Leduc is played but not graded.
- **Python 3.11 or 3.12 only,** because eval7 has no wheel for 3.13
  (DECISIONS 10). It has been tested on Windows only.

## Not this

No HUD, no connection to any poker site, and nothing that acts for you. `src/showdown/live`
is a suggest-only advisor for friendly, disclosed practice games (DECISIONS 9 and 29): it
is heads-up only and you feed it the hand; the screen reader was never built. It is not for
real-money play.

**Do not run showdown while a ClubWPT Gold client is open.** That includes the
equity tool, the charts, the trainer and the analyzer. ClubWPT Gold's
prohibited-tools page bans equity and range tools "while the game client is
open", and it also bans strategy charts and range matrices. Study after the
session is over (DECISIONS 13).

## License

MIT ([`LICENSE`](LICENSE)), except [`bridges/postflop/`](bridges/postflop/),
which links an AGPL solver and is licensed AGPL-3.0-or-later (see its README).
