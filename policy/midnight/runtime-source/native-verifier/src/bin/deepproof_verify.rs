
use midnight_serialize::{
    tagged_deserialize,
    Deserializable,
};

use midnight_transient_crypto::{
    curve::Fr,
    hash::transient_hash,
    proofs::{Proof, VerifierKey, PARAMS_VERIFIER},
};

use std::io::{self, Cursor, Read};

const MAX_PROOF_BYTES: usize = 65536;

const TRUSTED_KEY: &[u8] = include_bytes!(
    "../../../generated/person5-context-v1/keys/verifyCorroboration.verifier"
);

fn decode_hex(value: &str) -> Result<Vec<u8>, &'static str> {
    if value.len() != 64
        || !value.bytes().all(
            |b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)
        )
    {
        return Err("INVALID_PUBLIC_INPUT");
    }

    (0..64)
        .step_by(2)
        .map(|i| {
            u8::from_str_radix(&value[i..i + 2], 16)
                .map_err(|_| "INVALID_PUBLIC_INPUT")
        })
        .collect()
}

fn build_statement(
    member: &[u8],
    credential: &[u8],
    commitment: &[u8],
    context_digest: &[u8],
) -> Vec<Fr> {
    let mut inputs = vec![Fr::from(0)];

    for value in [member, credential, commitment, context_digest] {
        assert_eq!(value.len(), 32);

        inputs.push(
            Fr::from_le_bytes(&value[31..32]).unwrap()
        );

        inputs.push(
            Fr::from_le_bytes(&value[..31]).unwrap()
        );
    }

    let communication = transient_hash(&inputs);

    let mut statement = vec![
        Fr::from(0),
        communication,
    ];

    statement.extend(
        [0x10u64, 1, 1, 1, 1,
         0x11, 1, 1, 0x20]
            .into_iter().map(Fr::from)
    );

    statement.push(
        Fr::from_le_bytes(&context_digest[31..32]).unwrap()
    );

    statement.push(
        Fr::from_le_bytes(&context_digest[..31]).unwrap()
    );

    statement.extend(
        [0x91u64,
         0x10, 1, 1, 1, 0,
         0x11, 1, 1, 1, 1,
         0x91]
            .into_iter().map(Fr::from)
    );

    statement
}


fn verify() -> Result<(), (i32, &'static str)> {
    let args: Vec<String> = std::env::args().collect();

    if args.len() != 5 {
        return Err((2, "INVALID_ARGUMENTS"));
    }

    let member = decode_hex(&args[1])
        .map_err(|e| (2, e))?;

    let credential = decode_hex(&args[2])
        .map_err(|e| (2, e))?;

    let commitment = decode_hex(&args[3])
        .map_err(|e| (2, e))?;

    let context = decode_hex(&args[4])
        .map_err(|e| (2, e))?;

    let mut proof_bytes = Vec::new();

    io::stdin()
        .take((MAX_PROOF_BYTES + 1) as u64)
        .read_to_end(&mut proof_bytes)
        .map_err(|_| (3, "PROOF_READ_FAILED"))?;

    if proof_bytes.is_empty()
        || proof_bytes.len() > MAX_PROOF_BYTES
    {
        return Err((2, "INVALID_PROOF_SIZE"));
    }

    let header = b"midnight:proof-versioned:";

    if !proof_bytes.starts_with(header)
        || proof_bytes.get(header.len()) != Some(&1)
    {
        return Err((2, "UNSUPPORTED_PROOF_FORMAT"));
    }

    let mut reader = Cursor::new(
        &proof_bytes[header.len() + 1..]
    );

    let proof = Proof::deserialize(&mut reader, 0)
        .map_err(|_| (2, "INVALID_PROOF_ENCODING"))?;

    if reader.position() as usize
        != proof_bytes.len() - header.len() - 1
    {
        return Err((2, "TRAILING_PROOF_BYTES"));
    }

    let vk: VerifierKey =
        tagged_deserialize(Cursor::new(TRUSTED_KEY))
            .map_err(|_| (3, "VERIFIER_KEY_UNAVAILABLE"))?;

    let statement = build_statement(
        &member,
        &credential,
        &commitment,
        &context,
    );

    vk.verify(
        &*PARAMS_VERIFIER,
        &proof,
        statement.into_iter(),
    )
    .map_err(|_| (2, "CRYPTOGRAPHIC_VERIFICATION_FAILED"))?;

    Ok(())
}

fn main() {
    match std::panic::catch_unwind(verify) {
        Ok(Ok(())) => {
            println!("VERIFIED");
        }
        Ok(Err((code, reason))) => {
            println!("{}", reason);
            std::process::exit(code);
        }
        Err(_) => {
            println!("VERIFIER_INTERNAL_ERROR");
            std::process::exit(3);
        }
    }
}
