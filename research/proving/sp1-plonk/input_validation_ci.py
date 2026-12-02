"""Check synthetic input bounds and one exact published proof in both Go profiles."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import statistics
import subprocess

from xgo_qualification import FIXTURE, KEY, VERIFIER_SHA256, checked_bytes, checked_download, run, sha256

BASE = "a1c9fb90dbbf39a54f2a5acfeb4100270b9b96fd"
SOURCE = "research/proving/sp1-plonk/verifier.go"
SELECTED = ("verifier.go", "input_validation_test.go", "published_fixture_test.go",
            "go.mod", "go.sum", "sp1.mod", "sp1.sum")
TESTS = r"^(TestPublishedProof|TestRejectsInfinityPointEncoding|TestStatementInputPreflight)$"
BENCH = r"^BenchmarkVerifyWrappedProof$"
BEFORE_FAILURES = {"TestStatementInputPreflight", "TestStatementInputPreflight/zero_program_key"}


def selected_go_command(profile):
    return ["go", "test", "-mod=readonly", *(["-modfile=sp1.mod"] if profile == "sp1" else [])]


def read_events(output):
    counts = Counter()
    failures = set()
    for line in output.splitlines():
        if not line.startswith("{"):
            continue
        row = json.loads(line)
        if "Test" not in row or row.get("Action") not in ("pass", "fail", "skip"):
            continue
        counts[row["Action"]] += 1
        if row["Action"] == "fail":
            failures.add(row["Test"])
    return {name: counts[name] for name in ("pass", "fail", "skip")}, failures


def benchmark_samples(output):
    samples = []
    for line in output.splitlines():
        fields = line.split()
        if not fields or re.fullmatch(r"BenchmarkVerifyWrappedProof(?:-\d+)?", fields[0]) is None:
            continue
        if len(fields) != 8 or fields[3::2] != ["ns/op", "B/op", "allocs/op"]:
            raise ValueError("Unexpected Go benchmark result")
        samples.append({"iterations": int(fields[1]), "ns_per_op": float(fields[2]),
                        "bytes_per_op": int(fields[4]), "allocs_per_op": int(fields[6])})
    if len(samples) != 5:
        raise ValueError("Expected five published fixture measurements")
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=("upstream", "sp1"))
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    if run(["go", "version"], capture=True) != "go version go1.24.1 linux/amd64":
        raise ValueError("Expected Go 1.24.1 on Linux amd64")
    if run(["git", "rev-parse", "HEAD^"], capture=True) != BASE:
        raise ValueError("The qualification branch has a different baseline")
    baseline = run(["git", "show", f"{BASE}:{SOURCE}"], capture=True).encode() + b"\n"
    if sha256(baseline) != VERIFIER_SHA256:
        raise ValueError("The baseline verifier differs from its published source pin")

    work = args.work.resolve()
    work.mkdir()
    (work / "proof.json").write_bytes(checked_download(FIXTURE))
    (work / "key.bin").write_bytes(checked_download(KEY))
    env = {**os.environ, "SP1_PLONK_FIXTURE": str(work / "proof.json"), "SP1_PLONK_KEY": str(work / "key.bin")}
    checkout = Path(__file__).resolve().parent
    go_test = selected_go_command(args.profile)
    for phase in ("before", "after"):
        module = work / phase
        module.mkdir()
        pins = {}
        for name in SELECTED:
            data = baseline if name == "verifier.go" and phase == "before" else checked_bytes(checkout / name, 64 << 10)
            (module / name).write_bytes(data)
            pins[name] = sha256(data)
        result = subprocess.run([*go_test, "-json", "-count=1", "-run", TESTS, "."],
                                cwd=module, env=env, text=True, capture_output=True, timeout=180, check=False)
        counts, failures = read_events(result.stdout)
        expected = BEFORE_FAILURES if phase == "before" else set()
        if failures != expected or result.returncode != int(bool(expected)) or counts["skip"]:
            raise ValueError(f"Unexpected {phase} input or published proof test result")
        measured = subprocess.run([*go_test, "-run", "^$", "-bench", BENCH, "-benchmem",
                                   "-count=5", "-benchtime=500ms", "."], cwd=module, env=env,
                                  text=True, capture_output=True, timeout=120, check=True)
        samples = benchmark_samples(measured.stdout)
        print("R4_INPUT_RESULT " + json.dumps({
            "phase": phase, "profile": args.profile, "go": "go1.24.1 linux/amd64",
            "run_id": os.environ["GITHUB_RUN_ID"], "run_attempt": os.environ["GITHUB_RUN_ATTEMPT"],
            "qualification_commit": os.environ["GITHUB_SHA"], "source_sha256": pins,
            "fixture_sha256": FIXTURE[2], "key_sha256": KEY[2],
            "test_exit": result.returncode, "counts": counts, "failed_tests": sorted(failures),
            "benchmark_exit": measured.returncode, "samples": samples,
            "median_ns_per_op": statistics.median(x["ns_per_op"] for x in samples),
        }, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
