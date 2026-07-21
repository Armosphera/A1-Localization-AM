"""Repository-level C4 legal-source acquisition contract tests."""

from scripts import validate_legal_source_acquisition as validator


def test_repository_legal_source_acquisition_contract():
    assert validator.validate() == []
