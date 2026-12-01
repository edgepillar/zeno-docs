"""Verify a shortened-tail runner handoff against its supplied manifest digest."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from bind_replay import TAIL_SCOPES, read_regular
from circuit_stage import CIRCUIT_VERSION, KEY_BYTES, KEY_SHA256, RELEASE_ARCHIVE, SDK_COMMIT
from go_build import GO_VERSION, PROFILES
from program_setup import SDK_TAG, release_asset
from proof_run import ELF, FIXTURE_CLAIM_BYTES, REPLAY_FIXTURES, checked_file
from prover_build import LOCK_PINS


MAX_MANIFEST_BYTES = 64 << 10
SHA256 = re.compile("[0-9a-f]{64}")
FILENAME = re.compile("[A-Za-z0-9][A-Za-z0-9._-]*")
SOURCE_DIRECTORY = "research/proving/sp1-plonk"
SOURCE_REPOSITORIES = ("Zeno-L2/zeno-docs", "edgepillar/zeno-docs")
GO_LINUX_ARCHIVES = {
    "amd64": {"bytes": 59_909_419, "sha256": "a21ae5633a269bcd7e90cf767e48225633795e99d831742cbf3397064fee7712"},
    "arm64": {"bytes": 57_360_344, "sha256": "9bf234ea70ffec9347fdf6b22ce4add51717d3386a38a441e8c8743fceb5eaee"},
}
INPUT_SIZES = {
    "guest.elf": ELF["bytes"],
    "plonk_vk.bin": KEY_BYTES,
    "shortened-tail.draft.public": FIXTURE_CLAIM_BYTES,
    "shortened-tail.draft.witness": REPLAY_FIXTURES["shortened-tail"]["witness_bytes"],
}
DRAFT_SHA256 = {
    "13": {
        "shortened-tail.draft.public": "5a14bbcb0da6da81de5fbfe7cecd2370ba0bb5d8c844259ea0d712e6591c8e2d",
        "shortened-tail.draft.witness": "6e2a814cec144a018dc3a1e5d9f4c9c4f0e794c5f46c70a5e101ecda59b0f9ff",
    },
    "1": {
        "shortened-tail.draft.public": "8bf98c213d4240bbfab9100b22ce485d613a47c45e76aaeb8bf548e088a49297",
        "shortened-tail.draft.witness": "91fe1816c033a88314c22a19237d9a1162d6734c5736941f0fba0e791463f37d",
    },
}
SOURCE_FILES = {
    "README.md", "bind_replay.py", "circuit-archive.mjs", "circuit-release.json",
    "circuit_stage.py", "circuit_transfer.py", "go.mod", "go.sum", "go_build.py",
    "prepared_proof_test.go", "program_setup.py", "proof_run.py", "prover_build.py",
    "sp1.mod", "sp1.sum", "verifier.go", "verifier_test.go", "zeno_shortened_batch.rs",
}


def file_pins(files, required):
    if not isinstance(files, dict) or not required <= files.keys():
        raise ValueError("The manifest does not list every required file")
    pins = {}
    for name, entry in files.items():
        if (FILENAME.fullmatch(name) is None or not isinstance(entry, dict)
                or type(entry.get("bytes")) is not int or entry["bytes"] <= 0
                or not isinstance(entry.get("sha256"), str) or SHA256.fullmatch(entry["sha256"]) is None):
            raise ValueError("Invalid handoff file name, size or digest")
        pins[name] = {field: entry[field] for field in ("bytes", "sha256")}
    return pins


def check_runner_configuration(manifest):
    if manifest.get("circuit_archive") != RELEASE_ARCHIVE:
        raise ValueError("Handoff differs from the pinned circuit archive")
    if manifest.get("go_configurations") != PROFILES:
        raise ValueError("Handoff differs from the pinned Go configurations")
    expected_sp1 = {
        "repository": "succinctlabs/sp1", "revision": SDK_COMMIT, "version": SDK_TAG, "locks": LOCK_PINS,
    }
    if manifest.get("source_references", {}).get("sp1") != expected_sp1:
        raise ValueError("Handoff differs from the pinned SP1 sources")
    expected_targets = {
        arch: {
            "go": {"archive": f"{GO_VERSION}.linux-{arch}.tar.gz", "sha256": pin["sha256"]},
            "sp1_setup_cli": release_asset("Linux", arch),
        }
        for arch, pin in GO_LINUX_ARCHIVES.items()
    }
    if manifest.get("linux_targets") != expected_targets:
        raise ValueError("Handoff differs from the pinned Linux runner toolchain archives")


def handoff_pins(manifest_bytes, expected_sha256, *, batch_id="13"):
    if hashlib.sha256(manifest_bytes).hexdigest() != expected_sha256:
        raise ValueError("Handoff manifest differs from the supplied SHA-256")
    manifest = json.loads(manifest_bytes)
    if (manifest.get("scope") != "SYNTHETIC_TAIL_SP1_NATIVE_REPRODUCTION"
            or batch_id not in DRAFT_SHA256
            or manifest.get("range") != {"name": "shortened-tail", "start": "3", "end": "4", "batchId": batch_id}):
        raise ValueError("Expected the shortened-tail runner manifest for the selected batch ID")
    source = manifest["source_files"]
    if (source.get("repository") not in SOURCE_REPOSITORIES
            or source.get("directory") != SOURCE_DIRECTORY
            or re.fullmatch("[0-9a-f]{40}", source.get("revision", "")) is None):
        raise ValueError("Invalid handoff source revision")
    sources = file_pins(source["files"], SOURCE_FILES)
    inputs = file_pins(manifest["inputs"], INPUT_SIZES.keys())
    if ({name: pin["bytes"] for name, pin in inputs.items()} != INPUT_SIZES
            or inputs["guest.elf"] != ELF
            or inputs["plonk_vk.bin"] != {"bytes": KEY_BYTES, "sha256": KEY_SHA256}):
        raise ValueError("Handoff inputs differ from the pinned guest, key or replay profile")
    for name, digest in DRAFT_SHA256[batch_id].items():
        if inputs[name]["sha256"] != digest:
            raise ValueError("Handoff draft digest differs from the selected batch ID")
    check_runner_configuration(manifest)
    return source["revision"], sources, inputs


def check_directory(directory, pins):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected a real directory for handoff files")
    for name, pin in pins.items():
        checked_file(directory / name, pin)


def check_linux_toolchains(directory, architecture):
    go = GO_LINUX_ARCHIVES.get(architecture)
    if go is None:
        raise ValueError("Unsupported Linux toolchain architecture")
    setup = release_asset("Linux", architecture)
    pins = {
        f"{GO_VERSION}.linux-{architecture}.tar.gz": dict(go),
        Path(setup["url"]).name: {field: setup[field] for field in ("bytes", "sha256")},
    }
    check_directory(directory, pins)
    return pins


def git_read(directory, *args):
    try:
        record = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(directory), *args],
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"}, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=10, check=False,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("The local Git object check timed out") from None
    if record.returncode != 0:
        raise ValueError("A required handoff source object is unavailable in the local Git checkout")
    return record.stdout


def checked_git_blobs(directory, revision, pins):
    if re.fullmatch("[0-9a-f]{40}", revision) is None or git_read(directory, "cat-file", "-t", revision) != b"commit\n":
        raise ValueError("Expected the pinned source commit")
    for name, pin in pins.items():
        path = f"{SOURCE_DIRECTORY}/{name}"
        entry = git_read(directory, "ls-tree", "--full-tree", "-z", revision, "--", path)
        match = re.fullmatch(rb"100(?:644|755) blob ([0-9a-f]{40})\t(.+)\x00", entry)
        if match is None or match[2] != path.encode():
            raise ValueError(f"Expected a regular source file in the pinned commit: {name}")
        blob = match[1].decode("ascii")
        declared = git_read(directory, "cat-file", "-s", blob).strip()
        if declared != str(pin["bytes"]).encode():
            raise ValueError(f"Git source differs from its size pin: {name}")
        data = git_read(directory, "cat-file", "blob", blob)
        if len(data) != pin["bytes"] or hashlib.sha256(data).hexdigest() != pin["sha256"]:
            raise ValueError(f"Git source differs from its digest pin: {name}")
        yield data


def check_git_source(directory, revision, pins):
    for _ in checked_git_blobs(directory, revision, pins):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("manifest_sha256")
    parser.add_argument("source_directory")
    parser.add_argument("input_directory", nargs="?")
    parser.add_argument("--batch-id", choices=TAIL_SCOPES, default="13")
    parser.add_argument("--git-source", action="store_true", help="read pinned source objects from the supplied Git checkout")
    parser.add_argument("--linux-toolchains", nargs=2, metavar=("ARCH", "DIRECTORY"),
                        help="also check the Go and SP1 CLI archives for Linux amd64 or arm64")
    parser.add_argument("--emit-source", metavar="NAME", help="write a listed source blob from the pinned Git commit")
    args = parser.parse_args()
    if args.emit_source is None and args.input_directory is None:
        parser.error("input_directory is required for handoff verification")
    if args.emit_source is not None and (args.input_directory is not None or args.linux_toolchains):
        parser.error("--emit-source uses the Git checkout and does not take input or toolchain directories")
    toolchains = {}
    try:
        manifest = read_regular(args.manifest, MAX_MANIFEST_BYTES)
        revision, sources, inputs = handoff_pins(manifest, args.manifest_sha256, batch_id=args.batch_id)
        if args.emit_source is not None:
            name = args.emit_source
            if name not in sources:
                raise ValueError("Requested source file is not listed in the handoff manifest")
            payload = next(checked_git_blobs(args.source_directory, revision, {name: sources[name]}))
            sys.stdout.buffer.write(payload)
            return
        if args.git_source:
            check_git_source(args.source_directory, revision, sources)
        else:
            check_directory(args.source_directory, sources)
        check_directory(args.input_directory, inputs)
        if args.linux_toolchains:
            arch, directory = args.linux_toolchains
            toolchains["linux_toolchains"] = {"architecture": arch, "archives": check_linux_toolchains(directory, arch)}
    except OSError as error:
        raise SystemExit(f"Handoff file check failed: {error.strerror}") from None
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise SystemExit(f"Handoff verification failed: {error}") from None
    print(json.dumps({
        "status": "HANDOFF_FILES_MATCH",
        "manifest_sha256": args.manifest_sha256,
        "source_revision": revision,
        "source_mode": "GIT_OBJECTS" if args.git_source else "DIRECTORY",
        "batch_id": args.batch_id,
        "source_file_count": len(sources),
        "input_file_count": len(inputs),
        "sp1_commit": SDK_COMMIT,
        "circuit_version": CIRCUIT_VERSION,
        "go_version": GO_VERSION,
        "linux_architectures": sorted(GO_LINUX_ARCHIVES),
        **toolchains,
    }))


if __name__ == "__main__":
    main()
