"""Bind the retained shortened-tail fixture using a completed Zeno setup receipt."""

import argparse
import hashlib
import json
import os
import stat
import sys

from proof_run import (ELF, FIXTURE_CLAIM_BYTES, FIXTURE_EPOCH, FIXTURE_REGISTRY_ID,
                       FIXTURES_BY_SCOPE, fixture_parts, setup_program_key)


BATCH = "shortened-tail"
TAIL_SCOPES = {"13": "SYNTHETIC_FIXTURE_POLICY", "1": "SYNTHETIC_CHECKPOINT_POLICY"}
MAX_SETUP_RECEIPT_BYTES = 64 << 10


def read_regular(path, limit, *, exact=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= limit:
            raise ValueError("Expected a bounded regular input file")
        data = source.read(limit + 1)
    if len(data) != info.st_size or (exact and len(data) != limit):
        raise ValueError("Prepared replay input size differs")
    return data


def bind_fixture(setup_receipt, witness, public, *, scope, batch):
    key = setup_program_key(setup_receipt)
    fixture = FIXTURES_BY_SCOPE.get(scope, {}).get(batch)
    if fixture is None:
        raise ValueError("Expected a pinned version 2 fixture")
    if len(witness) != fixture["witness_bytes"] or len(public) != FIXTURE_CLAIM_BYTES:
        raise ValueError("Prepared replay input size differs")
    binding = bytes.fromhex(key + FIXTURE_REGISTRY_ID) + FIXTURE_EPOCH.to_bytes(8, "big")
    files = {}
    for name, data in (("witness", witness), ("public", public)):
        before, after = fixture_parts(data, name, batch, fixture)
        files[name] = before + binding + after
    digest = hashlib.sha256(files["public"]).digest()
    files["digest"] = bytes([digest[0] & 0x1F]) + digest[1:]
    interval = {"name": batch, "start": fixture["start"], "end": fixture["end"]}
    if "batch_id" in fixture:
        interval["batchId"] = fixture["batch_id"]
    manifest = {
        "scope": scope,
        "guestElfSha256": ELF["sha256"],
        "programVKey": key,
        "registryId": FIXTURE_REGISTRY_ID,
        "ranges": [interval],
        "artifacts": {
            f"{batch}.{name}": {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in files.items()
        },
    }
    return manifest, files


def bind_tail(setup_receipt, witness, public, *, batch_id="13"):
    if batch_id not in TAIL_SCOPES:
        raise ValueError("Unsupported shortened-tail batch ID")
    return bind_fixture(setup_receipt, witness, public, scope=TAIL_SCOPES[batch_id], batch=BATCH)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("witness")
    parser.add_argument("public")
    parser.add_argument("setup_receipt")
    parser.add_argument("artifact", choices=("manifest", "witness", "public", "digest"))
    parser.add_argument("--batch-id", choices=TAIL_SCOPES, default="13")
    args = parser.parse_args()
    setup = json.loads(read_regular(args.setup_receipt, MAX_SETUP_RECEIPT_BYTES))
    fixture = FIXTURES_BY_SCOPE[TAIL_SCOPES[args.batch_id]][BATCH]
    witness = read_regular(args.witness, fixture["witness_bytes"], exact=True)
    public = read_regular(args.public, FIXTURE_CLAIM_BYTES, exact=True)
    manifest, files = bind_tail(setup, witness, public, batch_id=args.batch_id)
    if args.artifact == "manifest":
        print(json.dumps(manifest))
    else:
        sys.stdout.buffer.write(files[args.artifact])


if __name__ == "__main__":
    main()
