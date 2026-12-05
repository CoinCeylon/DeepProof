import "dotenv/config";

import {
  MeshWallet,
  BlockfrostProvider,
  resolvePaymentKeyHash
} from "@meshsdk/core";

export interface BackendWalletContext {
  wallet: MeshWallet;
  provider: BlockfrostProvider;
  address: string;
  paymentKeyHash: string;
}

let walletContextPromise:
  Promise<BackendWalletContext> | null = null;

async function initialiseBackendWallet():
  Promise<BackendWalletContext> {

  const projectId =
    process.env.BLOCKFROST_PROJECT_ID?.trim();

  const mnemonic =
    process.env.CARDANO_WALLET_MNEMONIC?.trim();

  if (!projectId) {
    throw new Error("BLOCKFROST_CONFIGURATION_MISSING");
  }

  if (!projectId.startsWith("preprod")) {
    throw new Error("UNSUPPORTED_CARDANO_NETWORK");
  }

  if (!mnemonic) {
    throw new Error("BACKEND_WALLET_MNEMONIC_MISSING");
  }

  const words = mnemonic.split(/\s+/);

  if (words.length !== 24) {
    throw new Error("INVALID_BACKEND_WALLET_MNEMONIC");
  }

  const provider = new BlockfrostProvider(projectId);

  const wallet = new MeshWallet({
    networkId: 0,
    fetcher: provider,
    submitter: provider,
    key: {
      type: "mnemonic",
      words
    }
  });

  await wallet.init();

  const networkId = await wallet.getNetworkId();

  if (networkId !== 0) {
    throw new Error("INVALID_BACKEND_WALLET_NETWORK");
  }

  const address = await wallet.getChangeAddress();

if (!address.startsWith("addr_test1")) {
  throw new Error("INVALID_BACKEND_WALLET_ADDRESS");
}

const paymentKeyHash = resolvePaymentKeyHash(address);

if (!/^[a-f0-9]{56}$/.test(paymentKeyHash)) {
  throw new Error("INVALID_BACKEND_WALLET_KEY_HASH");
}

return {
  wallet,
  provider,
  address,
  paymentKeyHash
};
}

export function getBackendWallet():
  Promise<BackendWalletContext> {

  if (!walletContextPromise) {

    walletContextPromise =
      initialiseBackendWallet().catch(error => {

        walletContextPromise = null;

        throw error;
      });
  }

  return walletContextPromise;
}