"""The offline gate must run every test file, or say why it cannot.

scripts/test.sh names its pytest files explicitly, twice (a pytest branch
and a python -m pytest fallback). Hand-maintained lists drift: 26 test
files — including release-identity and packaging suites — were silently
invisible to CI when this guard was written. The contract locked here:

- every tests/test_*.py on disk is either named in scripts/test.sh or
  listed in MAIN_ONLY_TESTS with a reason;
- the two invocation branches name identical file sets, so fixing one
  and forgetting the other cannot recur.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Enforced only against the exact source state of main: any commit on any
# branch legitimately invalidates the signed tuple, so running these on
# feature branches would fail every PR for reasons unrelated to it. CI
# runs them in a main-only step instead (see .github/workflows/ci.yml).
MAIN_ONLY_TESTS = {
    "test_a1_release_tuple.py",
    "test_a1_promotion_attestation.py",
}


def _invocation_blocks() -> list[set[str]]:
    text = (ROOT / "scripts/test.sh").read_text(encoding="utf-8")
    blocks = []
    for match in re.finditer(r"(?:^|\n)\s*(?:pytest|python3 -m pytest)\s+-q\s*\\\n((?:\s+tests/test_[a-z0-9_]+\.py\s*\\?\n)+)", text):
        blocks.append(set(re.findall(r"tests/(test_[a-z0-9_]+\.py)", match.group(1))))
    return blocks


def test_every_test_file_is_run_or_excluded_with_reason() -> None:
    blocks = _invocation_blocks()
    assert blocks, "could not locate the pytest invocation blocks in scripts/test.sh"
    listed = set().union(*blocks)
    on_disk = {p.name for p in (ROOT / "tests").glob("test_*.py")}

    ghosts = sorted(listed - on_disk)
    assert not ghosts, f"scripts/test.sh names missing files: {ghosts}"

    unaccounted = sorted(on_disk - listed - MAIN_ONLY_TESTS)
    assert not unaccounted, (
        "test files invisible to the offline gate (add to scripts/test.sh "
        f"or to MAIN_ONLY_TESTS with a reason): {unaccounted}"
    )

    stale_exclusions = sorted(MAIN_ONLY_TESTS - on_disk)
    assert not stale_exclusions, f"MAIN_ONLY_TESTS names missing files: {stale_exclusions}"
    assert not (MAIN_ONLY_TESTS & listed), (
        "main-only tests must not also be in the branch-run list: "
        f"{sorted(MAIN_ONLY_TESTS & listed)}"
    )


def test_both_invocation_branches_run_the_same_files() -> None:
    blocks = _invocation_blocks()
    assert len(blocks) >= 2, "expected the pytest and python -m pytest fallback blocks"
    first = blocks[0]
    for i, other in enumerate(blocks[1:], start=2):
        assert other == first, (
            f"invocation block {i} differs from block 1: "
            f"only-in-1={sorted(first - other)} only-in-{i}={sorted(other - first)}"
        )
