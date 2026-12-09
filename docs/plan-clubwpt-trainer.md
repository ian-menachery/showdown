# ClubWPT Gold preflop trainer: 8-max, forced straddle, antes

Planned with Ian on 2026-12-09. Decisions: DECISIONS 69 (scope and limits) and 70 (the gate, set before code).

## The game
Cash, 8 players, blinds 0.20/0.50, a forced 1.00 straddle, and a 0.20 ante from everyone. That's 3.30 in the pot
before anyone acts: 3.3 straddles, against a normal game's 1.5 bb. Ian buys in for 100 BB ($50, which is only 50
straddles deep) and wants 200 BB ($100, 100 straddles) as well. The engine counts in straddles.

Pool, from Ian:
- opens are 3x the straddle most often, sometimes 4x;
- squeezes go to 5x or 6x;
- about 2 fish per table, who limp and then call raises, call opens too wide, rarely 3-bet, and never fold
  postflop;
- the regulars are more solid.

## Limits (ClubWPT's prohibited-tools page, DECISIONS 13)
- Study away from the table only. Showdown never runs while the ClubWPT client is open.
- No chart, rules sheet or range matrix at the table, in any form. The trainer's job is to make the ranges
  memorized.
- No scraping or reading the client or its Hand Analysis page. Ian can only view hands there; pool data comes from
  notes he types after a session.

## Build
1. Gate first (DECISIONS 70).
2. `Format` in `sixmax.py`: seats, preflop and postflop order, posts by seat, ante, stack, max limpers, open widths.
   `SIXMAX` is the default and matches today exactly. `CLUBWPT8` has these values:
   - preflop order UTG, MP, LJ, HJ, CO, BTN, SB, BB, STR;
   - posts SB 0.2, BB 0.5, STR 1.0;
   - ante 0.2;
   - stack 50 or 100.
3. Pool profile `data/clubwpt_pool.json`. It reuses the 7 types fitted on PokerStars data, labelled as coming from
   another site. The default table has 2 fish (station, weak-tight) and 6 regulars (standard, TAG). Opens are
   3x and 4x, squeezes 5-6x.
4. Spots at both depths:
   - open by seat (2.5x, 3x, 4x, plus 1 per limper);
   - facing 1 to 3 limpers (iso-raise, over-limp or fold);
   - facing a 3x or 4x open (fold, call or 3-bet, with squeeze risk behind).
5. Study tools:
   - a format and depth choice on the trainer page;
   - `showdown clubwpt sheet`, one memorizable line per seat and spot, built from `chart` and `range_text`;
   - a 10-drill warm-up that ends with "Close showdown before you open ClubWPT";
   - plain tells on the type cards.
6. Docs: README limits line, ROADMAP.

About 15 h. Later: the 200 BB realization fit, postflop, a post-session notes form that suggests a type per
player, and blinds/straddle defense.

## Status and limit (2026-12-09)
Steps 1 to 4 are built. Step 5 (the study tools) and step 6 are not: three models were gated and none passes
DECISIONS 70's known-answer bar (GATES.md, Gates CW, CW2 and CW3).
- Gate CW: six-max's fixed defence shares. LJ to CO open almost every hand.
- Gate CW2 (DECISIONS 71): every defence share times 1.57. The table over-defends; the BTN opens about 10%.
- Gate CW3 (DECISIONS 72, the default): the table folds 0.714 times as often as with fixed shares. Unopened
  widths are plausible: UTG 11%, LJ 22%, HJ 35%, CO 48%, BTN 45%. It fails on two points.

**The limit.** Not trusted, under any model: AA (and, by the same cause, other premiums) facing an open with two
or more players behind, where the engine may prefer to flat. A squeezer stacks off its whole squeeze range, so
inviting a squeeze pays. Also not trusted: the BTN's unopened width against the CO's. The last try, a squeeze fix
(DECISIONS 73), failed on paper: once squeezers fold to a jam, 72o flats opens. Ian chose to stop, so this limit is
the result and the study tools stay unbuilt.

## Reuse
- `sixmax.answer`, `chart`, `grade`, `why`, `describe_*`, `range_text`, `type_card`;
- `SixmaxSession` and its repeat queue;
- `sixmax_drill.Trainer`;
- `history.py` and the CSV export (rows gain a `format` field).
