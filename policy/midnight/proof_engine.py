"""Internal genuine Midnight proof generation and verification."""

import hashlib
import json
import subprocess
from pathlib import Path

from policy.midnight.context import (
    public_inputs,
    decode_proof,
)

VERIFIER_KEY_SHA256 = (
    "2c6417c107f34e72b0ee47f1cd8ee4788"
    "c2da7b52de1377ff0c24de5e41bbd2b"
)


NATIVE_EXECUTABLE_SHA256 = "f0f668c91ef6f9f22605219a47b3112bf01eab36c4df829daf13b9774da6a9af"

GENERATION_WORKER_SHA256 = "b46735aeee7131e81c0fe1174270ca89bac2056d5327022c7a053e0960df527e"


def verify_artifact_integrity(path, expected):
    try:
        with path.open("rb") as stream:
            actual = hashlib.file_digest(
                stream, "sha256"
            ).hexdigest()
    except OSError:
        raise ProofEngineError(
            "Runtime artifact unavailable"
        ) from None

    if actual != expected:
        raise ProofEngineError(
            "Runtime artifact integrity mismatch"
        )


class ProofEngineError(RuntimeError):
    pass


class ProofEngine:
    def __init__(self, *, worker, verifier, node="node"):
        self.worker = Path(worker).resolve(strict=True)
        self.verifier = Path(verifier).resolve(strict=True)
        self.node = node

        self.validate_integrity()

    def validate_integrity(self):
        verify_artifact_integrity(
            self.worker, GENERATION_WORKER_SHA256
        )
        verify_artifact_integrity(
            self.verifier, NATIVE_EXECUTABLE_SHA256
        )

    def generate(self, *, context, credential, secret):
        self.validate_integrity()

        if not isinstance(secret, bytes) or len(secret) != 32:
            raise ProofEngineError("Invalid private witness")

        for context_key, credential_key in (
            ("corroboratorId", "memberId"),
            ("credentialId", "credentialId"),
            ("commitmentVersion", "commitmentVersion"),
            ("credentialVersion", "credentialVersion"),
        ):
            if context[context_key] != credential[credential_key]:
                raise ProofEngineError("Credential binding mismatch")

        inputs = public_inputs(
            context,
            credential["credentialCommitment"]
        )

        payload = {
            "secretHex": secret.hex(),
            "memberDigest": inputs[0].hex(),
            "credentialDigest": inputs[1].hex(),
            "expectedCommitment": inputs[2].hex(),
            "contextDigest": inputs[3].hex(),
        }

        try:
            result = subprocess.run(
                [self.node, str(self.worker)],
                input=json.dumps(payload).encode("utf-8"),
                capture_output=True,
                timeout=60,
                check=False,
            )

            if result.returncode != 0:
                raise ProofEngineError("Proof generation failed")

            proof = result.stdout.decode("ascii")
            decode_proof(proof)

        except (
            OSError,
            subprocess.TimeoutExpired,
            ValueError,
        ):
            raise ProofEngineError(
                "Proof generation unavailable"
            ) from None

        finally:
            payload.clear()

        reference = self.verify(
            context=context,
            commitment=credential["credentialCommitment"],
            proof=proof,
        )

        return {
            "proof": proof,
            "proofRef": reference,
            "proofDigest": hashlib.sha256(
                decode_proof(proof)
            ).hexdigest(),
            "contextDigest": inputs[3].hex(),
            "verifierKeySha256": VERIFIER_KEY_SHA256,
        }

    def verify(self, *, context, commitment, proof):
        verify_artifact_integrity(
            self.verifier, NATIVE_EXECUTABLE_SHA256
        )

        inputs = public_inputs(context, commitment)
        raw = decode_proof(proof)

        try:
            result = subprocess.run(
                [str(self.verifier), *(v.hex() for v in inputs)],
                input=raw,
                capture_output=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise ProofEngineError(
                "Native verifier unavailable"
            ) from None

        if result.returncode == 2:
            raise ProofEngineError("Proof rejected")

        if (
            result.returncode != 0
            or result.stdout != b"VERIFIED\n"
        ):
            raise ProofEngineError("Native verification failed")

        return hashlib.sha256(
            b"DeepProof:midnight-proof-ref:v1\x00"
            + bytes.fromhex(VERIFIER_KEY_SHA256)
            + b"".join(inputs)
            + hashlib.sha256(raw).digest()
        ).hexdigest()
