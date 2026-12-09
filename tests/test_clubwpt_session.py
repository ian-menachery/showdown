"""ClubWPT drills in the trainer session: the format, the depth, the pool's types (DECISIONS 69, 70)."""

from __future__ import annotations

import pytest

from showdown import clubwpt as C
from showdown import history
from showdown import sixmax as S
from showdown.bot.sessions import PlayError, SixmaxSession


def _session(tmp_path, **kw) -> SixmaxSession:
    kw = {"fmt": "clubwpt8", "families": ("sixmax", "open"), "samples": 1_500} | kw
    return SixmaxSession(None, log_dir=tmp_path, **kw)


def test_a_clubwpt_drill_is_8_handed_in_straddles_with_the_pool_types(tmp_path) -> None:
    s = _session(tmp_path, stack=100.0, seed=3)
    for _ in range(4):
        v = s.new_hand()
        assert v["unit"] == "str" and v["limits"] == C.LIMITS
        assert [x["seat"] for x in v["seats"]] == list(S.CLUBWPT8.seats)
        assert v["family_name"].startswith("ClubWPT 8-max")
        assert "100 str, blinds 0.2/0.5, straddle 1, ante 0.2" in v["headline"]
        assert any("PokerStars hands, another site" in line for line in v["ranges"])
        typed = [x for x in v["seats"] if "card" in x]
        assert typed and all("another site" in x["card"] for x in typed)
        r = s.act(v["actions"][0]["action"])["result"]
        assert r["standard"].endswith("str).")
    row = s.rows[-1]
    assert row["format"] == "clubwpt8" and row["stack"] == 100.0
    assert all(name.startswith("ClubWPT 100 str ") for name in s.summary()["misses_by_spot"])
    assert history._spot_name(row).startswith("ClubWPT 100 str ")


def test_the_depth_is_drawn_when_unset(tmp_path) -> None:
    s = _session(tmp_path, families=("sixmax",), seat="BTN", seed=5)
    stacks = set()
    for _ in range(8):
        s.new_hand()
        stacks.add(s._current.spot.stack)
        s.act(s._actions()[0])
    assert stacks == {50.0, 100.0}


@pytest.mark.parametrize(
    ("kw", "match"),
    [
        ({"fmt": "ninemax"}, "format must be"),
        ({"stack": 75.0}, "stack must be 50 or 100"),
        ({"seat": "MP"}, "seat must be UTG, LJ, HJ, CO, BTN, SB, BB or STR"),
        ({"ante": 0.5}, "ante must be 0.2"),
        ({"kind": "unknown"}, "type must be one of"),
        ({"families": ("pushfold",)}, "no drill fits"),
    ],
)
def test_bad_clubwpt_filters_are_refused(tmp_path, kw, match) -> None:
    with pytest.raises(PlayError, match=match):
        _session(tmp_path, **kw)


def test_the_mixes_are_types_and_six_max_refuses_them(tmp_path) -> None:
    s = _session(tmp_path, kind="pool", seat="STR", seed=1)
    v = s.new_hand()
    assert v["actions"][0]["action"] == "check"
    assert {x["type"] for x in v["seats"] if "type" in x} == {"pool"}
    with pytest.raises(PlayError, match="type must be one of"):
        SixmaxSession(None, kind="pool", log_dir=tmp_path)


def test_the_pool_mixes_and_cards() -> None:
    pool = C.load_pool()
    t = pool.types
    # A mix's ratio is the weighted mean of its members' (standard counts as 1 throughout).
    ratio = {k: t[k].ratio.get("behind_call", 1.0) for k in ("station", "weak-tight", "tag")}
    want = (ratio["station"] + ratio["weak-tight"] + 3 * 1.0 + 3 * ratio["tag"]) / 8
    assert t["pool"].ratio["behind_call"] == pytest.approx(want)
    fish = (t["station"].rates["limp"] + t["weak-tight"].rates["limp"]) / 2
    assert t["fish"].rates["limp"] == pytest.approx(fish)
    assert "Tells:" in pool.type_card("station") and "another site" in pool.type_card("station")
    assert pool.type_card("pool").startswith("ClubWPT pool (a mix of types")
    assert C.spot_label(S.Spot("CO", 2, 0.2, fmt=S.CLUBWPT8)) == "CO vs 2 limpers"
    op = pool.opener("UTG")
    assert C.spot_label(S.OpenSpot("BTN", op, 3.0, 0.2, fmt=S.CLUBWPT8)) == "BTN vs UTG open to 3"
