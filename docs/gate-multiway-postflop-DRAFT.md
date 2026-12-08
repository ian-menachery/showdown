# Draft gate: multiway postflop live advice (not yet in DECISIONS)

Status: draft written 2026-12-08, **not pre-registered**. It becomes binding only when Ian approves it and it is
copied into DECISIONS.md as a numbered entry before any code is written (DECISIONS 11). Bars are not changed
after results.

## What it adds
Roadmap Goal 2 step 3. For a live spot with 2 or more opponents still in the hand, the postflop advisor returns
a call/fold/bet/check from equity against each opponent's range, labelled approximate. Preflop multiway already
goes through the six-max EV engine (the `/live` six-max section). Heads-up is unchanged.

## What it does not claim
No claim that the advice is strategically good. It is the existing equity heuristic extended to k opponents.
No solver is involved; the flop library (DECISIONS 40) is not used.

## Rule (fixed now)
With k opponents the fair share of equity is 1 / (k + 1).
- Facing a bet: call when equity >= to_call / (pot + to_call) + CALL_MARGIN (existing constants), else fold.
- No bet to face: bet when equity >= 1 / (k + 1) + 0.10, size = pot x the existing per-street fraction, else check.
  For k = 1 this is 0.60, the current heads-up bar.
- Equity is the hero's share against all k ranges at once (Monte Carlo on the flop, enumeration on turn and
  river when the range sizes allow).

## Bars (all absolute, all must pass)
1. **Equity is right.** On 20 fixed 3-handed river spots, Monte Carlo equity is within 0.5 percentage points of
   exact enumeration. On 20 fixed flop spots with 5,000 samples, within 1.5 pp of a 200,000-sample run.
2. **Label.** Every multiway suggestion's `source` says "approximate" and names the player count. 100% of
   500 random frames.
3. **Monotone in k.** For the same hero hand, board, pot and bet, the bet threshold never falls as k grows, and
   hero equity vs k+1 random ranges never exceeds equity vs k (property test over 200 random spots).
4. **No crash.** 500 random multiway frames through the tracker and advisor raise 0 exceptions; an
   unreadable frame returns "no suggestion", not an error.
5. **Latency.** Median of 20 flop spots at k = 2 is at most 300 ms on AC power, idle machine (same bar and
   conditions as DECISIONS 36).
6. **Heads-up unchanged.** The existing heads-up live tests pass without edits.

## Open choices for Ian
- Is fair share + 0.10 the right bet bar for k >= 2? It is the only judgement call in the rule.
- Is a tracker change (it ignores any hand with more than 2 players, `live/tracker.py:73`) wanted now, or only
  the manual `/live` page with a players field first? Recommended: the `/live` page first (about 3 h), tracker later.
- Estimated total: 8 h (roadmap); about 5 h if the tracker is left out.
