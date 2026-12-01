import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { performance } from "node:perf_hooks";
import { pathToFileURL } from "node:url";

const [sdkDir, verifierFile] = process.argv.slice(2);
assert(sdkDir && verifierFile, "Usage: node smt-bench.mts <sdk-directory> <local-sdk-verifier-bundle>");
const sdkRequire = createRequire(resolve(sdkDir, "package.json"));
const { sha3_256 } = sdkRequire("@noble/hashes/sha3") as { sha3_256(input: Uint8Array): Uint8Array };
const zero: Uint8Array = new Uint8Array(32);
const depthLimit = 256;
const profiles = ["full", "compressed"] as const;

type Profile = (typeof profiles)[number];
type Entry = { path: Uint8Array; value: Uint8Array };
type TreeNode = {
    sum: Uint8Array;
    leaf?: Entry;
    left?: TreeNode | null;
    right?: TreeNode | null;
};
type Trace = { leaf: Entry; siblings: Uint8Array[] };
type Counts = {
    leaf_hashes: number;
    branch_hashes: number;
    singleton_padding: number;
    permutations: number;
};

const newCounts = (): Counts => ({ leaf_hashes: 0, branch_hashes: 0, singleton_padding: 0, permutations: 0 });
const pathBit = (path: Uint8Array, level: number) => (path[level >> 3] >> (7 - (level % 8))) & 1;
const root = (node: TreeNode | null | undefined) => node?.sum ?? zero;
const hex = (data: Uint8Array) => Buffer.from(data).toString("hex");
const bytes = (data: string) => Uint8Array.from(Buffer.from(data, "hex"));

class TreeHash {
    readonly profile: Profile;
    readonly stats: Counts | undefined;

    constructor(profile: Profile, stats?: Counts) {
        this.profile = profile;
        this.stats = stats;
    }

    leaf(e: Entry): Uint8Array {
        const prefix = this.profile === "compressed" ? 1 : 0;
        const preimage = new Uint8Array(prefix + 32 + e.value.length);
        preimage.set(e.path, prefix);
        preimage.set(e.value, prefix + 32);
        if (this.stats) {
            this.stats.leaf_hashes++;
            this.stats.permutations += 1 + Math.floor(preimage.length / 136);
        }
        return sha3_256(preimage);
    }

    branch(left: Uint8Array, right: Uint8Array): Uint8Array {
        if (left === zero && right === zero) return zero;
        const prefix = this.profile === "compressed" ? 1 : 0;
        const preimage = new Uint8Array(prefix + 64);
        if (prefix !== 0) preimage[0] = 1;
        preimage.set(left, prefix);
        preimage.set(right, prefix + 32);
        if (this.stats) {
            this.stats.branch_hashes++;
            this.stats.permutations++;
        }
        return sha3_256(preimage);
    }

    fold(path: Uint8Array, sum: Uint8Array, sibling: Uint8Array, level: number): Uint8Array {
        return pathBit(path, level) === 0 ? this.branch(sum, sibling) : this.branch(sibling, sum);
    }

    terminal(leaf: Entry, depth: number): Uint8Array {
        let sum = this.leaf(leaf);
        if (this.profile === "full") {
            if (this.stats) this.stats.singleton_padding += depthLimit - depth;
            for (let level = depthLimit - 1; level >= depth; level--) {
                sum = this.fold(leaf.path, sum, zero, level);
            }
        }
        return sum;
    }

    build(entries: Entry[], start = 0, end = entries.length, depth = 0): TreeNode | null {
        const size = end - start;
        if (size === 0) return null;
        if (size === 1) return { leaf: entries[start], sum: this.terminal(entries[start], depth) };
        let lo = start;
        let hi = end;
        while (lo < hi) {
            const mid = (lo + hi) >>> 1;
            if (pathBit(entries[mid].path, depth) === 0) lo = mid + 1;
            else hi = mid;
        }
        const left = this.build(entries, start, lo, depth + 1);
        const right = this.build(entries, lo, end, depth + 1);
        return { left, right, sum: this.branch(root(left), root(right)) };
    }

    replay(trace: Trace): Uint8Array {
        let sum = this.terminal(trace.leaf, trace.siblings.length);
        for (let level = trace.siblings.length - 1; level >= 0; level--) {
            sum = this.fold(trace.leaf.path, sum, trace.siblings[level], level);
        }
        return sum;
    }
}

function fixtureHash(label: string, index: number): Uint8Array {
    const data = Buffer.alloc(label.length + 8);
    data.write(label);
    data.writeBigUInt64BE(BigInt(index), label.length);
    return sha3_256(data);
}

function fixture(size: number): Entry[] {
    return Array.from({ length: size }, (_, i) => ({
        path: fixtureHash("zeno-smt-rfc/path/", i),
        value: fixtureHash("zeno-smt-rfc/value/", i),
    })).sort((a, b) => Buffer.compare(a.path, b.path));
}

function traceMember(node: TreeNode | null | undefined, path: Uint8Array): Trace {
    const siblings: Uint8Array[] = [];
    while (node && !node.leaf) {
        if (pathBit(path, siblings.length) === 0) {
            siblings.push(root(node.right));
            node = node.left;
        } else {
            siblings.push(root(node.left));
            node = node.right;
        }
    }
    assert(node?.leaf && Buffer.compare(node.leaf.path, path) === 0);
    return { leaf: node.leaf, siblings };
}

function readBatch(node: TreeNode | null, entries: Entry[]): Trace[] {
    const traces: Trace[] = [];
    for (let input = 0; input < 64; input++) {
        const reads = input < 34 ? 15 : 14;
        for (let j = 0; j < reads; j++) {
            const index = (traces.length * 1973 + 61) % entries.length;
            traces.push(traceMember(node, entries[index].path));
        }
    }
    return traces;
}

type ProofVector = { key: string; present: boolean; value: string | null; serialized: string };
type Vector = {
    expected_root: string;
    expected_inclusion_proof?: ProofVector;
    expected_non_inclusion_proof?: ProofVector;
};
type SDKHash = { getBytes: () => Uint8Array };
type SDK = {
    verifyProofByPath(root: SDKHash, path: SDKHash, value: Uint8Array, proof: Uint8Array): boolean;
    verifyAbsenceByPath(root: SDKHash, path: SDKHash, proof: Uint8Array): boolean;
};

async function validatePinnedSDK() {
    const sdk = await import(pathToFileURL(verifierFile).href) as SDK;
    const data = readFileSync(resolve(sdkDir, "test/fixtures/smt-v1-test-vectors.json"), "utf8");
    const { vectors } = JSON.parse(data) as { vectors: Vector[] };
    const sdkHash = (value: string) => ({ getBytes: () => bytes(value) });
    let checked = 0;
    for (const vector of vectors) {
        for (const proof of [vector.expected_inclusion_proof, vector.expected_non_inclusion_proof]) {
            if (!proof) continue;
            const expected = sdkHash(vector.expected_root);
            const path = sdkHash(proof.key);
            const serialized = bytes(proof.serialized);
            const result = proof.present
                ? sdk.verifyProofByPath(expected, path, bytes(proof.value ?? ""), serialized)
                : sdk.verifyAbsenceByPath(expected, path, serialized);
            assert(result);
            checked++;
        }
    }
    assert(checked > 0);
    console.log("SDK_V1_VALID_PROOFS", checked);
}

type Operation = { label: string; profile: Profile; size: number; run: () => Uint8Array };
const operations: Operation[] = [];
for (const size of [1024, 4096]) {
    const entries = fixture(size);
    for (const profile of profiles) {
        const build = newCounts();
        const fold = newCounts();
        const model = new TreeHash(profile);
        const measuredBuild = new TreeHash(profile, build);
        const measuredFold = new TreeHash(profile, fold);
        const tree = measuredBuild.build(entries);
        const traces = readBatch(tree, entries);
        const depths = traces.map((trace) => trace.siblings.length);
        for (const trace of traces) {
            assert.deepEqual(measuredFold.replay(trace), root(tree));
        }
        console.log("SMT_DATA " + JSON.stringify({
            size, profile, root: hex(root(tree)), build, fold, witnesses: traces.length,
            depth_sum: depths.reduce((a, b) => a + b, 0), depth_max: Math.max(...depths),
        }));
        operations.push({ label: "build", profile, size, run: () => root(model.build(entries)) });
        if (size === 4096) {
            operations.push({
                label: "fold930", profile, size,
                run: () => {
                    let last = zero;
                    for (const trace of traces) last = model.replay(trace);
                    return last;
                },
            });
        }
    }
}

await validatePinnedSDK();

const emptyValue = { path: zero, value: new Uint8Array(0) };
const lastBit = new Uint8Array(32);
lastBit[31] = 1;
for (const profile of profiles) {
    const model = new TreeHash(profile);
    const deep = model.build([emptyValue, { path: lastBit, value: Uint8Array.of(1) }]);
    assert.deepEqual(model.replay(traceMember(deep, zero)), root(deep));
    assert.notDeepEqual(root(model.build([emptyValue])), root(model.build([])));
}

const noble = JSON.parse(readFileSync(resolve(sdkDir, "node_modules/@noble/hashes/package.json"), "utf8")) as { version: string };
console.log("RUNTIME " + JSON.stringify({ node: process.version, platform: process.platform, architecture: process.arch, noble: noble.version }));
let sink = zero;
for (const operation of operations) sink = operation.run();

for (let sample = 1; sample <= 5; sample++) {
    const order = sample % 2 === 1 ? operations : [...operations].reverse();
    for (const operation of order) {
        let iterations = 0;
        const start = performance.now();
        let elapsed: number;
        do {
            sink = operation.run();
            iterations++;
            elapsed = performance.now() - start;
        } while (elapsed < 180 && iterations < 1024);
        console.log("TIMING_DATA " + JSON.stringify({
            sample, profile: operation.profile, size: operation.size, workload: operation.label,
            iterations, ns_per_op: Math.round(elapsed * 1e6 / iterations),
        }));
    }
}
console.log("CHECKSUM " + hex(sink));
