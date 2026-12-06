from scripts.environment_checks import (
    classify_cuda_gate,
    is_expected_isolated_environment,
    pip_check_passes,
)


def test_cuda_gate_cannot_pass_when_cuda_is_not_verified() -> None:
    assert classify_cuda_gate(cuda_available=False, smoke_passed=False) == "NOT_VERIFIED"
    assert classify_cuda_gate(cuda_available=False, smoke_passed=True) == "NOT_VERIFIED"


def test_cuda_gate_requires_both_device_and_smoke_result() -> None:
    assert classify_cuda_gate(cuda_available=True, smoke_passed=True) == "PASS"
    assert classify_cuda_gate(cuda_available=True, smoke_passed=False) == "FAIL"


def test_environment_must_be_the_expected_isolated_venv() -> None:
    assert is_expected_isolated_environment(
        actual_prefix=r"C:\project\venv",
        actual_base_prefix=r"C:\Python312",
        expected_prefix=r"C:\project\venv",
    )
    assert not is_expected_isolated_environment(
        actual_prefix=r"C:\project\.venv-v2",
        actual_base_prefix=r"C:\Python312",
        expected_prefix=r"C:\project\venv",
    )
    assert not is_expected_isolated_environment(
        actual_prefix=r"C:\Python312",
        actual_base_prefix=r"C:\Python312",
        expected_prefix=r"C:\project\venv",
    )


def test_pip_check_requires_success_exit_and_clean_output() -> None:
    assert pip_check_passes(0, "No broken requirements found.")
    assert not pip_check_passes(0, "broken requirement: example")
    assert not pip_check_passes(1, "No broken requirements found.")
