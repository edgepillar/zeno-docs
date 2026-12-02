"""Exercise the two upstream Go test paths with the R4 release-fixture overlay."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess

from xgo_qualification import (
    NODE_REVISION, NODE_TREE, OVERLAY_FILES, checked_bytes, run, sha256,
    stage_node, stage_positive_fixture,
)

SOURCE = Path("qualification-node")
PROFILES = ("baseline", "candidate")
LANES = ("ordinary", "pre-release")
VERSIONS = {"baseline": r"go1\.23(?:\.[0-9]+)?", "candidate": r"go1\.24\.1"}
MODULE_VERSIONS = {
    "github.com/consensys/gnark": "v0.14.0",
    "github.com/consensys/gnark-crypto": "v0.19.0",
}
TEST_COMMAND = ("go", "test", "-json", "-failfast", "-p", "1", "./...")


def report(kind, profile, lane, fields):
    print(f"R4_NODE_{kind} " + json.dumps({
        "profile": profile, "lane": lane, "node_source": NODE_REVISION, "node_tree": NODE_TREE,
        "qualification_commit": os.environ["GITHUB_SHA"], "run_id": os.environ["GITHUB_RUN_ID"],
        "run_attempt": os.environ["GITHUB_RUN_ATTEMPT"], **fields,
    }, sort_keys=True), flush=True)


def prepare(source, checkout, profile):
    stage_node(source)
    if profile == "candidate":
        stage_positive_fixture(source, checkout)
        mod = source / "go.mod"
        raw = checked_bytes(mod, 64 << 10)
        if raw.count(b"\ngo 1.23\n") != 1:
            raise ValueError("Unexpected baseline Go directive")
        mod.write_bytes(raw.replace(b"\ngo 1.23\n", b"\ngo 1.24.1\n", 1))


def effective_version(source, profile):
    version = run(["go", "version"], cwd=source, capture=True)
    if re.fullmatch(r"go version " + VERSIONS[profile] + r" linux/amd64", version) is None:
        raise ValueError("The installed Go toolchain differs from the selected module profile")
    return version


def configure(source, profile):
    version = effective_version(source, profile)
    dependencies = {}
    paths = ("go.mod", "go.sum")
    if profile == "candidate":
        run(["go", "mod", "edit", *[f"-require={name}@{v}" for name, v in MODULE_VERSIONS.items()]], cwd=source)
        run(["go", "mod", "tidy"], cwd=source, timeout=480)
        for name, expected in MODULE_VERSIONS.items():
            mod = json.loads(run(["go", "list", "-m", "-json", name], cwd=source, capture=True))
            if (mod["Path"], mod["Version"], mod.get("Replace")) != (name, expected, None):
                raise ValueError("The candidate dependency differs from its pinned upstream module")
            dependencies[name] = mod["Version"]
        paths = OVERLAY_FILES
    return {
        "go": version, "modules": dependencies,
        "files_sha256": {name: sha256(checked_bytes(source / name, 192 << 10)) for name in paths},
    }


def summarize_test_events(lines):
    tests = Counter()
    packages = Counter()
    failed_packages = set()
    failed_tests = set()
    diagnostics = []
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            if len(diagnostics) < 8:
                diagnostic = re.sub(r'(?:/home/|/tmp/|/Users/|/Volumes/)\S+', "[runner path]", line.strip())
                if diagnostic and not re.search(r'(?i)token|credential|secret|private key|password', diagnostic):
                    diagnostics.append(diagnostic[:180])
            continue
        package, action = event.get("Package"), event.get("Action")
        if action not in ("pass", "fail", "skip") or not isinstance(package, str):
            continue
        test = event.get("Test")
        counter = tests if test else packages
        counter[action] += 1
        if action == "fail":
            failed_packages.add(package)
            if test:
                failed_tests.add(package + ":" + test)
    return {
        "test_events": {action: tests[action] for action in ("pass", "fail", "skip")},
        "package_events": {action: packages[action] for action in ("pass", "fail", "skip")},
        "failed_packages": sorted(failed_packages),
        "failed_tests": sorted(failed_tests),
        "diagnostics": diagnostics,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("prepare", "configure", "test"))
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("lane", choices=LANES)
    args = parser.parse_args()
    if args.step == "prepare":
        prepare(SOURCE, Path(__file__).resolve().parent, args.profile)
        return
    if args.step == "configure":
        report("MODULE", args.profile, args.lane, configure(SOURCE, args.profile))
        return
    version = effective_version(SOURCE, args.profile)
    with subprocess.Popen(TEST_COMMAND, cwd=SOURCE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace") as process:
        summary = summarize_test_events(process.stdout)
        code = process.wait()
    report("TEST_RESULT", args.profile, args.lane, {"go": version, "command": TEST_COMMAND, "actual_exit": code, **summary})
    raise SystemExit(code)


if __name__ == "__main__":
    main()
