package sp1plonk

import (
	"strings"
	"testing"

	"github.com/consensys/gnark-crypto/ecc/bn254/fr"
	plonk "github.com/consensys/gnark/backend/plonk/bn254"
)

func TestStatementInputPreflight(t *testing.T) {
	// These buffers contain synthetic headers and an empty proof body.
	v := &Verifier{key: new(plonk.VerifyingKey), selector: [4]byte{1, 2, 3, 4}}
	header := make([]byte, WrappedProofSize)
	copy(header[:4], v.selector[:])
	copy(header[36:68], recursionRoot[:])

	program := [32]byte{31: 1}
	var modulus [32]byte
	fr.Modulus().FillBytes(modulus[:])
	for _, tc := range []struct {
		name    string
		program [32]byte
		digest  [32]byte
		root    [32]byte
		error   string
	}{
		{name: "zero_program_key", root: recursionRoot, error: "program verification key is zero"},
		{
			name: "noncanonical_scalar", program: modulus, root: recursionRoot,
			error: "SP1 public input 0",
		},
		{
			name: "digest_width", program: program, digest: [32]byte{0x20}, root: recursionRoot,
			error: "digest exceeds 253 bits",
		},
		{
			name: "recursion_root", program: program, root: [32]byte{},
			error: "unexpected SP1 recursion root",
		},
	} {
		t.Run(tc.name, func(t *testing.T) {
			copy(header[36:68], tc.root[:])
			_, err := v.prepareStatement(tc.program, tc.digest, header)
			if err == nil || !strings.Contains(err.Error(), tc.error) {
				t.Fatalf("expected %q, got %v", tc.error, err)
			}
		})
	}
}
