"""Small, deterministic helpers shared by the environment verifier and tests."""

from __future__ import annotations

import os


def is_expected_isolated_environment(
    *, actual_prefix: str, actual_base_prefix: str, expected_prefix: str
) -> bool:
    """Check that Python is running from the requested venv, not its base Python."""
    def normalized(path: str) -> str:
        return os.path.normcase(os.path.realpath(os.path.abspath(path)))

    return normalized(actual_prefix) == normalized(expected_prefix) and normalized(
        actual_prefix
    ) != normalized(actual_base_prefix)


def pip_check_passes(exit_code: int, output: str) -> bool:
    """Require pip check's successful exit and its canonical clean result."""
    return exit_code == 0 and output.strip().casefold() == "no broken requirements found."


def classify_cuda_gate(*, cuda_available: bool, smoke_passed: bool) -> str:
    """Keep a missing CUDA device distinct from a verified failure."""
    if not cuda_available:
        return "NOT_VERIFIED"
    return "PASS" if smoke_passed else "FAIL"
