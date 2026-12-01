package smtbench

import (
	"bytes"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"sort"
	"testing"

	"github.com/zenon-network/go-zenon/common/trie"
	"golang.org/x/crypto/sha3"
)

const depthLimit = 256

type digest [32]byte
type profile string

const (
	fullDepth  profile = "full"
	compressed profile = "compressed"
)

type entry struct {
	path  digest
	value []byte
}

type node struct {
	sum         digest
	leaf        *entry
	left, right *node
}

type counts struct {
	Leaves       int `json:"leaf_hashes"`
	Branches     int `json:"branch_hashes"`
	Padding      int `json:"singleton_padding"`
	Permutations int `json:"permutations"`
}

type treeHash struct {
	profile profile
	stats   *counts
}

func (h treeHash) leafHash(e entry) digest {
	prefix := 0
	if h.profile == compressed {
		prefix = 1
	}
	preimage := make([]byte, prefix, prefix+32+len(e.value))
	preimage = append(preimage, e.path[:]...)
	preimage = append(preimage, e.value...)
	if h.stats != nil {
		h.stats.Leaves++
		h.stats.Permutations += 1 + len(preimage)/136
	}
	return sha3.Sum256(preimage)
}

func (h treeHash) branch(left, right digest) digest {
	if left == (digest{}) && right == (digest{}) {
		return digest{}
	}
	var input [65]byte
	input[0] = 1
	copy(input[1:33], left[:])
	copy(input[33:], right[:])
	if h.stats != nil {
		h.stats.Branches++
		h.stats.Permutations++
	}
	if h.profile == compressed {
		return sha3.Sum256(input[:])
	}
	return sha3.Sum256(input[1:])
}

func (h treeHash) fold(path digest, sum, sibling digest, level int) digest {
	if pathBit(path, level) == 0 {
		return h.branch(sum, sibling)
	}
	return h.branch(sibling, sum)
}

func (h treeHash) terminal(e entry, depth int) digest {
	sum := h.leafHash(e)
	if h.profile == fullDepth {
		if h.stats != nil {
			h.stats.Padding += depthLimit - depth
		}
		for level := depthLimit - 1; level >= depth; level-- {
			sum = h.fold(e.path, sum, digest{}, level)
		}
	}
	return sum
}

func pathBit(path digest, level int) byte {
	return path[level/8] >> (7 - level%8) & 1
}

func root(n *node) digest {
	if n == nil {
		return digest{}
	}
	return n.sum
}

func (h treeHash) build(entries []entry, depth int) *node {
	switch len(entries) {
	case 0:
		return nil
	case 1:
		return &node{leaf: &entries[0], sum: h.terminal(entries[0], depth)}
	default:
		split := sort.Search(len(entries), func(i int) bool {
			return pathBit(entries[i].path, depth) == 1
		})
		left := h.build(entries[:split], depth+1)
		right := h.build(entries[split:], depth+1)
		return &node{left: left, right: right, sum: h.branch(root(left), root(right))}
	}
}

type trace struct {
	leaf     entry
	siblings []digest // root first, including empty siblings on shared prefixes
}

func traceMember(n *node, path digest) trace {
	var siblings []digest
	for n != nil && n.leaf == nil {
		if pathBit(path, len(siblings)) == 0 {
			siblings = append(siblings, root(n.right))
			n = n.left
		} else {
			siblings = append(siblings, root(n.left))
			n = n.right
		}
	}
	if n == nil || n.leaf.path != path {
		panic("traceMember requires a member of the benchmark fixture")
	}
	return trace{leaf: *n.leaf, siblings: siblings}
}

func (h treeHash) replay(t trace) digest {
	sum := h.terminal(t.leaf, len(t.siblings))
	for level := len(t.siblings) - 1; level >= 0; level-- {
		sum = h.fold(t.leaf.path, sum, t.siblings[level], level)
	}
	return sum
}

func fixtureHash(label string, index uint64) digest {
	data := binary.BigEndian.AppendUint64([]byte(label), index)
	return sha3.Sum256(data)
}

func fixture(size int) []entry {
	entries := make([]entry, size)
	for i := range entries {
		value := fixtureHash("zeno-smt-rfc/value/", uint64(i))
		entries[i] = entry{
			path: fixtureHash("zeno-smt-rfc/path/", uint64(i)), value: value[:],
		}
	}
	sort.Slice(entries, func(i, j int) bool {
		return bytes.Compare(entries[i].path[:], entries[j].path[:]) < 0
	})
	return entries
}

func readBatch(n *node, entries []entry) []trace {
	traces := make([]trace, 0, 930)
	for input := 0; input < 64; input++ {
		reads := 14
		if input < 34 {
			reads++
		}
		for j := 0; j < reads; j++ {
			index := (len(traces)*1973 + 61) % len(entries)
			traces = append(traces, traceMember(n, entries[index].path))
		}
	}
	return traces
}

func productionRoot(t *testing.T, entries []entry) digest {
	t.Helper()
	paths := make([]trie.Path, 0, len(entries))
	values := make([][]byte, 0, len(entries))
	for _, e := range entries {
		paths = append(paths, trie.Path(e.path))
		values = append(values, e.value)
	}
	got, err := trie.RootOfLeaves(paths, values)
	if err != nil {
		t.Fatal(err)
	}
	return digest(got)
}

func TestPhase3Model(t *testing.T) {
	zero := entry{path: digest{}, value: []byte{}}
	lastBit := entry{path: digest{31: 1}, value: []byte{1}}
	for _, entries := range [][]entry{nil, {zero}, {zero, lastBit}, fixture(1024), fixture(4096)} {
		h := treeHash{profile: fullDepth}
		if got, want := root(h.build(entries, 0)), productionRoot(t, entries); got != want {
			t.Fatalf("full-depth model differs from go-zenon for %d entries", len(entries))
		}
	}

	v2 := treeHash{profile: compressed}
	single := root(v2.build([]entry{zero}, 0))
	if single == (digest{}) || single != sha3.Sum256(make([]byte, 33)) {
		t.Fatal("compressed empty-value singleton must retain a present leaf")
	}
	withNeighbor := v2.build([]entry{zero, lastBit}, 0)
	for _, e := range []entry{zero, lastBit} {
		if v2.replay(traceMember(withNeighbor, e.path)) != root(withNeighbor) {
			t.Fatal("compressed replay must support the full depth")
		}
	}
	for _, size := range []int{1024, 4096} {
		entries := fixture(size)
		for _, p := range []profile{fullDepth, compressed} {
			var buildStats, replayStats counts
			n := (treeHash{profile: p, stats: &buildStats}).build(entries, 0)
			traces := readBatch(n, entries)
			maxDepth, totalDepth := 0, 0
			for _, member := range traces {
				depth := len(member.siblings)
				maxDepth = max(maxDepth, depth)
				totalDepth += depth
				if (treeHash{profile: p, stats: &replayStats}).replay(member) != n.sum {
					t.Fatal("member replay differs from bulk root")
				}
			}
			if p == fullDepth {
				tr := trie.NewCompactTree()
				for _, e := range entries {
					tr.Insert(trie.Path(e.path), e.value)
				}
				if digest(tr.Root()) != n.sum {
					t.Fatalf("CompactTree root differs for %d entries", size)
				}
				member := traces[len(traces)/2]
				present, value, proof := tr.ProveByPath(trie.Path(member.leaf.path))
				ok, err := trie.VerifyProofByPath(tr.Root(), trie.Path(member.leaf.path), member.leaf.value, proof)
				if !present || !bytes.Equal(value, member.leaf.value) || !ok || err != nil {
					t.Fatalf("go-zenon proof API disagrees on the synthetic fixture: %v", err)
				}
			}
			data, err := json.Marshal(map[string]any{
				"size": size, "profile": p, "root": hex.EncodeToString(n.sum[:]),
				"build": buildStats, "fold": replayStats, "witnesses": len(traces),
				"depth_sum": totalDepth, "depth_max": maxDepth,
			})
			if err != nil {
				t.Fatal(err)
			}
			fmt.Printf("SMT_DATA %s\n", data)
		}
	}
}

var digestSink digest

func BenchmarkPhase3(b *testing.B) {
	for _, size := range []int{1024, 4096} {
		entries := fixture(size)
		for _, p := range []profile{fullDepth, compressed} {
			h := treeHash{profile: p}
			b.Run(fmt.Sprintf("build/%d/%s", size, p), func(b *testing.B) {
				for b.Loop() {
					digestSink = root(h.build(entries, 0))
				}
			})
			if size == 4096 {
				traces := readBatch(h.build(entries, 0), entries)
				b.Run(fmt.Sprintf("fold930/%d/%s", size, p), func(b *testing.B) {
					for b.Loop() {
						for _, member := range traces {
							digestSink = h.replay(member)
						}
					}
				})
			}
		}
	}
}
