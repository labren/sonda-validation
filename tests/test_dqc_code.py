"""
Unit tests for core.dqc.dqc_code — the SQL builder for the 3-char
DQC string  Alg3 | Alg2 | Alg1  (Alg k = k-th digit from the RIGHT).

Convention (INPE reference files):
  - After the FIRST failing algorithm (flag 2), every later algorithm is
    written 5 ("not evaluated"), '0' placeholders included.
  - A 5 (missing data) never changes any other digit.
  - Without a failure, '0' placeholders stay '0'.

The SQL is executed in DuckDB (the production engine) against literal flags.
"""

import itertools

import pytest

from core.dqc import dqc_code


def _eval(con, r1, r2=None, r3=None):
    """Evaluate dqc_code over one row of literal flags; returns the string."""
    cols = {"a": r1, "b": r2, "c": r3}
    select = ", ".join(f"{v} AS {k}" for k, v in cols.items() if v is not None)
    args = [k for k, v in cols.items() if v is not None]
    sql = f"SELECT {dqc_code(*args)} FROM (SELECT {select})"
    return con.execute(sql).fetchone()[0]


def _reference(flags):
    """Independent oracle: walk Alg1, Alg2, Alg3 in order; once one has failed
    (2) every later algorithm is written '5'. flags = [Alg1, Alg2, Alg3] where
    an unimplemented algorithm is '0'. Returned string is Alg3|Alg2|Alg1."""
    out, failed = [], False
    for f in flags:
        out.append("5" if failed else str(f))
        failed = failed or f == 2
    return "".join(reversed(out))


class TestDqcCodeThreeAlgorithms:
    # Hand-written table: first failure position × later algorithm outcome.
    @pytest.mark.parametrize(
        "r1, r2, r3, expected",
        [
            (9, 9, 9, "999"),  # nothing fails
            (2, 9, 9, "552"),  # Alg1 fails → Alg2, Alg3 not evaluated
            (2, 2, 2, "552"),  # later fails are hidden too
            (2, 5, 5, "552"),
            (9, 2, 9, "529"),  # Alg2 fails → Alg3 not evaluated
            (9, 2, 2, "529"),
            (9, 9, 2, "299"),  # Alg3 fails — last algorithm, nothing to hide
            (5, 9, 9, "995"),  # 5 never propagates
            (9, 5, 9, "959"),
            (9, 9, 5, "599"),
            (5, 5, 5, "555"),
            (5, 2, 9, "525"),  # Alg1 missing does not stop Alg2's failure from hiding Alg3
            (5, 9, 2, "295"),
            (9, 5, 2, "259"),  # Alg2 missing, Alg3 still evaluated
        ],
    )
    def test_hand_computed_codes(self, con, r1, r2, r3, expected):
        assert _eval(con, r1, r2, r3) == expected

    @pytest.mark.parametrize("r1, r2, r3", list(itertools.product([2, 5, 9], repeat=3)))
    def test_all_27_combinations_match_reference(self, con, r1, r2, r3):
        assert _eval(con, r1, r2, r3) == _reference([r1, r2, r3])

    def test_output_is_always_three_chars(self, con):
        for r1, r2, r3 in itertools.product([2, 5, 9], repeat=3):
            assert len(_eval(con, r1, r2, r3)) == 3


class TestDqcCodePlaceholders:
    """'0' placeholders (algorithm not implemented) become 5 only after a failure."""

    @pytest.mark.parametrize(
        "r1, expected",
        [
            (9, "009"),  # rh pass
            (5, "005"),  # missing does not trigger the "not evaluated" rule
            (2, "552"),  # rh fail → both placeholders written 5
        ],
    )
    def test_single_algorithm(self, con, r1, expected):
        assert _eval(con, r1) == expected

    @pytest.mark.parametrize(
        "r1, r2, expected",
        [
            (9, 9, "099"),  # press / par / lux pass
            (2, 9, "552"),  # Alg1 fail
            (2, 5, "552"),
            (9, 2, "529"),  # Alg2 fail → placeholder becomes 5
            (5, 2, "525"),
            (9, 5, "059"),  # 5 does not touch the placeholder
            (5, 9, "095"),
            (5, 5, "055"),
        ],
    )
    def test_two_algorithms(self, con, r1, r2, expected):
        assert _eval(con, r1, r2) == expected

    @pytest.mark.parametrize("r1, r2", list(itertools.product([2, 5, 9], repeat=2)))
    def test_two_algorithms_match_reference(self, con, r1, r2):
        assert _eval(con, r1, r2) == _reference([r1, r2, 0])

    @pytest.mark.parametrize("r1", [2, 5, 9])
    def test_one_algorithm_matches_reference(self, con, r1):
        assert _eval(con, r1) == _reference([r1, 0, 0])
