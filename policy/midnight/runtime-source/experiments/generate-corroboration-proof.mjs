
process.on("uncaughtException", () => {
    process.stderr.write("PROOF_GENERATION_FAILED\n");
    process.exit(1);
});

process.on("unhandledRejection", () => {
    process.stderr.write("PROOF_GENERATION_FAILED\n");
    process.exit(1);
});

import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import * as runtime from '@midnight-ntwrk/compact-runtime';

import {
    ZKConfigProvider
} from '@midnight-ntwrk/midnight-js-types';

import {
    httpClientProvingProvider
} from '@midnight-ntwrk/midnight-js-http-client-proof-provider';

import {
    Contract,
    ledger
} from '../generated/person5-context-v1/contract/index.js';

const CIRCUIT_ID = 'verifyCorroboration';

const artifactRoot = new URL(
    '../generated/person5-context-v1/',
    import.meta.url
);


const chunks = [];
let inputLength = 0;

for await (const chunk of process.stdin) {
    inputLength += chunk.length;
    if (inputLength > 4096) {
        throw new Error("Input too large");
    }
    chunks.push(chunk);
}

const vector = JSON.parse(
    Buffer.concat(chunks).toString("utf8")
);

const fromHex = (value) => {
    assert.match(value, /^[0-9a-f]{64}$/);
    return new Uint8Array(Buffer.from(value, 'hex'));
};

const sha256 = (value) =>
    createHash('sha256').update(value).digest('hex');

const secret = fromHex(vector.secretHex);
const member = fromHex(vector.memberDigest);
const credential = fromHex(vector.credentialDigest);
const commitment = fromHex(vector.expectedCommitment);
const contextDigest = fromHex(vector.contextDigest);

class LocalZKConfigProvider extends ZKConfigProvider {

    validate(id) {
        if (id !== CIRCUIT_ID) {
            throw new Error('Unknown circuit: ' + id);
        }
    }

    async getZKIR(id) {
        this.validate(id);

        return new Uint8Array(
            await readFile(
                new URL(`zkir/${id}.bzkir`, artifactRoot)
            )
        );
    }

    async getProverKey(id) {
        this.validate(id);

        return new Uint8Array(
            await readFile(
                new URL(`keys/${id}.prover`, artifactRoot)
            )
        );
    }

    async getVerifierKey(id) {
        this.validate(id);

        return new Uint8Array(
            await readFile(
                new URL(`keys/${id}.verifier`, artifactRoot)
            )
        );
    }

    async getArtifactRuntimeVersion() {
        return '0.21.0';
    }
}

async function execute(witnessSecret) {

    const contract = new Contract({
        credentialSecret: (context) => [
            context.privateState,
            witnessSecret
        ]
    });

    const coinPublicKey = '00'.repeat(32);

    const initial = await contract.initialState(
        runtime.createConstructorContext(
            {},
            coinPublicKey
        )
    );

    const context = runtime.createCircuitContext({
        circuitId: CIRCUIT_ID,
        contractAddress: runtime.dummyContractAddress(),
        coinPublicKeyOrZswapState: coinPublicKey,
        contractState: initial.currentContractState.data,
        privateState: initial.currentPrivateState
    });

    return await contract.circuits.verifyCorroboration(
        context,
        member,
        credential,
        commitment,
        contextDigest
    );
}


const execution = await execute(secret);

const state = ledger(
    execution.context.callContext.currentQueryContext.state
);

assert.equal(state.verified, true);
assert.deepEqual(state.verifiedContext, contextDigest);

const trace = execution.context.callProofDataTrace;
assert.equal(trace.length, 1);

const data = trace[0];

const preimage = runtime.proofDataIntoSerializedPreimage(
    data.input,
    data.output,
    data.publicTranscript,
    data.privateTranscriptOutputs,
    CIRCUIT_ID
);

const configProvider = new LocalZKConfigProvider();

const verifierKey =
    await configProvider.getVerifierKey(CIRCUIT_ID);

assert.equal(
    sha256(verifierKey),
    "2c6417c107f34e72b0ee47f1cd8ee4788c2da7b52de1377ff0c24de5e41bbd2b"
);

const provider = httpClientProvingProvider(
    "http://127.0.0.1:6300",
    configProvider,
    { timeout: 30000 }
);

await provider.check(preimage, CIRCUIT_ID);

const proof = await provider.prove(
    preimage,
    CIRCUIT_ID
);

assert.ok(proof instanceof Uint8Array);
assert.ok(proof.length > 0 && proof.length <= 65536);

process.stdout.write(
    Buffer.from(proof).toString("base64")
);
