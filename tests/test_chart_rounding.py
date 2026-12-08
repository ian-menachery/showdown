"""A mixed class never prints as "." or "100" (review 2026-12-07, finding 7)."""

import numpy as np

from showdown.pushfold import chart


def test_tiny_and_near_one_probabilities_read_as_mixed() -> None:
    probs = np.zeros(169)
    probs[0], probs[1], probs[2], probs[3] = 0.004, 0.996, 0.0, 1.0
    cells = chart(probs).splitlines()[1].split()[1:]
    assert cells[:4] == ["1", "99", ".", "100"]
