"""Fail-closed checks for the isolated Phase 01 Windows environment."""

from __future__ import annotations

import argparse
import importlib.metadata
import platform
import sqlite3
import subprocess
import sys
from pathlib import Path

from environment_checks import classify_cuda_gate, is_expected_isolated_environment, pip_check_passes


EXPECTED = {
    "torch": "2.11.0+cu128",
    "torchvision": "0.26.0+cu128",
    "numpy": "2.5.4",
    "opencv-python": "5.1.0.95",
    "Pillow": "13.0.0",
}


class CheckFailure(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailure(message)


def run_check(name: str, check) -> bool:
    try:
        detail = check()
        print(f"PASS {name}: {detail}")
        return True
    except Exception as exc:  # print a concise diagnostic and continue collecting checks
        print(f"FAIL {name}: {type(exc).__name__}: {exc}")
        return False


def check_interpreter(expected_root: Path) -> str:
    require(sys.version_info[:2] == (3, 12), f"expected Python 3.12, got {sys.version.split()[0]}")
    require(platform.architecture()[0] == "64bit" and sys.maxsize > 2**32, "Python is not 64-bit")
    require(
        is_expected_isolated_environment(
            actual_prefix=sys.prefix,
            actual_base_prefix=sys.base_prefix,
            expected_prefix=str(expected_root),
        ),
        f"interpreter prefix {sys.prefix!r} is not isolated at {str(expected_root)!r}",
    )
    return f"{sys.executable}; Python {sys.version.split()[0]} x64"


def check_versions() -> str:
    found = {name: importlib.metadata.version(name) for name in EXPECTED}
    mismatches = [f"{name}={found[name]} (expected {version})" for name, version in EXPECTED.items() if found[name] != version]
    require(not mismatches, "; ".join(mismatches))
    return ", ".join(f"{name}={version}" for name, version in found.items())


def check_pip(expected_root: Path) -> str:
    module = subprocess.run(
        [sys.executable, "-m", "pip", "--version"], capture_output=True, text=True, check=False
    )
    require(module.returncode == 0, f"python -m pip --version exited {module.returncode}: {module.stderr.strip()}")
    module_line = module.stdout.strip()
    require(str(expected_root).casefold() in module_line.casefold(), f"pip resolves outside venv: {module_line}")
    check = subprocess.run(
        [sys.executable, "-m", "pip", "check"], capture_output=True, text=True, check=False
    )
    output = (check.stdout + check.stderr).strip()
    require(pip_check_passes(check.returncode, output), f"pip check exit={check.returncode}: {output}")
    return f"{module_line}; {output}"


def check_cuda_smokes() -> str:
    import torch
    import torchvision
    from torchvision.ops import nms

    require(torch.cuda.is_available(), f"CUDA unavailable; torch reports {torch.version.cuda}")
    device = torch.device("cuda:0")
    tensor = torch.tensor([1.0, 2.0, 3.0, 8.0], device=device)
    total = float(tensor.sum().item())
    torch.cuda.synchronize(device)
    require(total == 14.0, f"CUDA arithmetic returned {total}, expected 14")

    boxes_cpu = torch.tensor(
        [[0, 0, 10, 10], [1, 1, 11, 11], [20, 20, 30, 30]], dtype=torch.float32
    )
    scores_cpu = torch.tensor([0.9, 0.8, 0.7], dtype=torch.float32)
    expected = torch.tensor([0, 2], dtype=torch.long)
    cpu_result = nms(boxes_cpu, scores_cpu, 0.5)
    cuda_result = nms(boxes_cpu.to(device), scores_cpu.to(device), 0.5)
    require(torch.equal(cpu_result, expected), f"CPU NMS returned {cpu_result.tolist()}")
    require(torch.equal(cuda_result.cpu(), expected), f"CUDA NMS returned {cuda_result.cpu().tolist()}")

    model = torch.nn.Linear(16, 8, device=device)
    inputs = torch.randn(32, 16, device=device, requires_grad=False)
    with torch.autocast(device_type="cuda", dtype=torch.float16):
        loss = model(inputs).float().square().mean()
    loss.backward()
    torch.cuda.synchronize(device)
    require(model.weight.grad is not None and bool(torch.isfinite(model.weight.grad).all()), "AMP backward gradient is missing or non-finite")
    return f"device={torch.cuda.get_device_name(device)}; torch CUDA={torch.version.cuda}; tensor_sum={total}; CPU/CUDA NMS and AMP backward passed"


def check_cv() -> str:
    import cv2
    import numpy as np

    bgr = np.array([[[10, 20, 30]]], dtype=np.uint8)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    require(rgb.tolist() == [[[30, 20, 10]]], f"BGR to RGB conversion returned {rgb.tolist()}")
    source = np.zeros((48, 64, 3), dtype=np.uint8)
    source[:, :, :] = (15, 90, 210)
    ok, encoded = cv2.imencode(".jpg", source)
    require(ok and encoded.size > 0, "OpenCV JPEG encode failed")
    decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    require(decoded is not None and decoded.shape == (48, 64, 3), "OpenCV JPEG decode dimensions failed")
    return f"cv2={cv2.__version__}; BGR/RGB and JPEG 64x48 passed"


def check_sqlite() -> str:
    with sqlite3.connect(":memory:") as connection:
        connection.execute("CREATE TABLE smoke (value INTEGER NOT NULL)")
        connection.execute("INSERT INTO smoke VALUES (14)")
        result = connection.execute("SELECT value FROM smoke").fetchone()
    require(result == (14,), f"SQLite returned {result!r}")
    return "in-memory insert/select returned 14"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cpu-diagnostic",
        action="store_true",
        help="run host checks only; this can never satisfy the CUDA readiness gate",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    expected_venv = root / "venv"
    results = [
        run_check("interpreter", lambda: check_interpreter(expected_venv)),
        run_check("package versions", check_versions),
        run_check("pip module and dependency consistency", lambda: check_pip(expected_venv)),
        run_check("OpenCV and image codecs", check_cv),
        run_check("SQLite", check_sqlite),
    ]
    if args.cpu_diagnostic:
        cuda_state = classify_cuda_gate(cuda_available=False, smoke_passed=False)
        print(f"NOT VERIFIED CUDA gate: {cuda_state}; CPU diagnostic cannot pass Phase 01")
        results.append(False)
    else:
        cuda_verified = False
        cuda_passed = run_check("CUDA, torchvision NMS, AMP forward/backward", check_cuda_smokes)
        try:
            import torch

            cuda_verified = bool(torch.cuda.is_available())
        except Exception:
            pass
        gate = classify_cuda_gate(cuda_available=cuda_verified, smoke_passed=cuda_passed)
        print(f"{gate} CUDA gate")
        results.append(gate == "PASS")
    passed = sum(results)
    print(f"Environment result: {passed}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
