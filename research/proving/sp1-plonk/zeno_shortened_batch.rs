//! CPU PLONK example for the pinned SP1 v6.10.0 SDK workspace.

use std::{
    env,
    fs::{File, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
};

use anyhow::{Context, Result, bail, ensure};
use sp1_primitives::io::sha256_hash;
use sp1_sdk::{
    HashableKey, ProveRequest, Prover, ProverClient, ProvingKey, SP1_CIRCUIT_VERSION, SP1Proof,
    SP1Stdin,
};

const ELF_BYTES: usize = 8_516_112;
const ELF_SHA256: &str = "9391cba7cb5d0778c6997bfc0160f96869a8b76b58afb55677321de75d1bc6bc";
const KEY_SHA256: &str = "5a093a2fcb46394f5cadfe55c44d4d572fad9cec7aeb38026b0278322ef07fac";
const RECURSION_ROOT: &str = "002f850ee998974d6cc00e50cd0814b098c05bfade466d28573240d057f25352";
const WRAPPED_PROOF_BYTES: usize = 964;

fn read_bounded(path: &Path, limit: usize) -> Result<Vec<u8>> {
    ensure!(
        path.symlink_metadata()?.is_file(),
        "expected a regular input file"
    );
    let mut bytes = Vec::new();
    File::open(path)?
        .take((limit + 1) as u64)
        .read_to_end(&mut bytes)?;
    ensure!(bytes.len() <= limit, "input exceeds its byte limit");
    Ok(bytes)
}

fn open_output(path: &Path, scratch: &Path) -> Result<File> {
    let metadata = path.symlink_metadata()?;
    ensure!(
        metadata.is_file() && metadata.len() == 0 && path.canonicalize()?.starts_with(scratch),
        "expected an empty registered output file in managed scratch"
    );
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        ensure!(
            metadata.nlink() == 1,
            "output has multiple filesystem links"
        );
    }
    Ok(OpenOptions::new().write(true).open(path)?)
}

#[tokio::main]
async fn main() -> Result<()> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let [elf, witness, expected, program_key, proof_out, public_out] = args.as_slice() else {
        bail!(
            "usage: zeno_shortened_batch ELF WITNESS EXPECTED_PUBLIC PROGRAM_KEY PROOF_OUT PUBLIC_OUT"
        );
    };
    ensure!(
        SP1_CIRCUIT_VERSION == "v6.1.0",
        "expected the v6.1.0 circuit version"
    );
    ensure!(
        env::var("SP1_CIRCUIT_MODE").as_deref().unwrap_or("release") == "release"
            && env::var_os("SP1_DUMP").is_none(),
        "expected release circuit mode and no debug dump"
    );
    let circuits = PathBuf::from(
        env::var_os("SP1_PLONK_CIRCUIT_PATH").context("supply the verified PLONK circuit base")?,
    )
    .join(SP1_CIRCUIT_VERSION);
    ensure!(
        circuits
            .join(".complete")
            .symlink_metadata()
            .context("stage the verified PLONK release artifacts before starting the SDK")?
            .is_file(),
        "expected a completed release circuit installation"
    );
    let key = read_bounded(&circuits.join("plonk_vk.bin"), 34_368)?;
    ensure!(
        key.len() == 34_368 && hex::encode(sha256_hash(&key)) == KEY_SHA256,
        "release verification key differs"
    );

    let elf = read_bounded(Path::new(elf), ELF_BYTES)?;
    ensure!(
        elf.len() == ELF_BYTES && hex::encode(sha256_hash(&elf)) == ELF_SHA256,
        "guest ELF differs"
    );
    let witness = read_bounded(Path::new(witness), 8_208)?;
    let expected = read_bounded(Path::new(expected), 636)?;
    let program_key = program_key
        .to_str()
        .context("expected a program key in hex")?;
    let program = hex::decode(program_key)?;
    ensure!(
        expected.len() == 636
            && expected.starts_with(b"zeno:settlement-claim:v1\0")
            && witness.starts_with(b"zeno:admitted-batch-witness:v2\0")
            && witness.get(91..123) == Some(program.as_slice())
            && &expected[103..135] == program.as_slice(),
        "prepared inputs differ from the authorized program or fixture profile"
    );
    let scratch =
        PathBuf::from(env::var_os("SPV_TASK_SCRATCH").context("supply managed task scratch")?)
            .canonicalize()?;
    ensure!(
        env::temp_dir().canonicalize()?.starts_with(&scratch),
        "set the prover temporary directory inside managed scratch"
    );
    let proof_out = Path::new(proof_out);
    let public_out = Path::new(public_out);
    ensure!(
        proof_out.canonicalize()? != public_out.canonicalize()?,
        "proof and public output paths must differ"
    );
    let mut proof_file = open_output(proof_out, &scratch)?;
    let mut public_file = open_output(public_out, &scratch)?;

    let prover = ProverClient::builder().cpu().build().await;
    let proving_key = prover.setup(elf.into()).await?;
    let verifying_key = proving_key.verifying_key();
    ensure!(
        verifying_key.bytes32() == format!("0x{}", hex::encode(&program)),
        "setup program key differs"
    );
    let mut stdin = SP1Stdin::new();
    stdin.write_vec(witness);
    let proof = prover.prove(&proving_key, stdin).plonk().await?;
    ensure!(
        proof.public_values.as_slice() == expected.as_slice(),
        "guest public values differ from the prepared claim"
    );
    let SP1Proof::Plonk(plonk) = &proof.proof else {
        bail!("expected a PLONK proof");
    };
    ensure!(
        plonk.public_inputs[1] == proof.public_values.hash_bn254().to_string(),
        "proof public-values digest differs from the prepared SHA-256 profile"
    );
    prover.verify(&proof, verifying_key, None)?;
    let wrapped = proof.bytes();
    let recursion_root = hex::decode(RECURSION_ROOT)?;
    ensure!(
        wrapped.len() == WRAPPED_PROOF_BYTES
            && wrapped[..4] == [0x5a, 0x09, 0x3a, 0x2f]
            && wrapped[4..36] == [0; 32]
            && &wrapped[36..68] == recursion_root.as_slice(),
        "proof envelope differs from the pinned release profile"
    );
    public_file.write_all(proof.public_values.as_slice())?;
    proof_file.write_all(&wrapped)?;
    println!(
        "verified shortened batch proof with claim SHA-256 {} and proof SHA-256 {}",
        hex::encode(sha256_hash(&expected)),
        hex::encode(sha256_hash(&wrapped))
    );
    Ok(())
}
