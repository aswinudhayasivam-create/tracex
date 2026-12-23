"""Venue outcomes on the Ethereum Attestation Service (Sepolia testnet).

One wallet writes what it did about one dossier. Another wallet can disagree.
Neither can edit the other's record. Run from radar/ with a TEST wallet's key in
TRACEX_VENUE_KEY:

    python -m app.attest register
    python -m app.attest sign RX-02 path/to/dossier.json "held"
    python -m app.attest read 0x<uid>
"""
from __future__ import annotations

import os
import sys
import time
from hashlib import sha256

from eth_abi import decode, encode
from eth_abi.packed import encode_packed
from eth_account import Account
from eth_utils import keccak

from app import chain

EAS = "0xC2679fBD37d54388Ce493F1DB75320D236e1815e"
REGISTRY = "0x0a7E2Ff54e76B8E6659aedc9103FB21c038050D0"
ZERO = "0x" + "0" * 40
SCHEMA = "bytes32 dossierSha256,string ringId,string outcome,bool isTestWallet"
FIELDS = ["bytes32", "string", "string", "bool"]
SCHEMA_UID = keccak(encode_packed(["string", "address", "bool"], [SCHEMA, ZERO, True]))
REQUEST = "(bytes32,(address,uint64,bool,bytes32,bytes,uint256))"
RECORD = "(bytes32,bytes32,uint64,uint64,uint64,bytes32,address,address,bool,bytes)"


def call_data(signature: str, types: list[str], values: list) -> str:
    return "0x" + (keccak(text=signature)[:4] + encode(types, values)).hex()


def register_data() -> str:
    return call_data("register(string,address,bool)", ["string", "address", "bool"], [SCHEMA, ZERO, True])


def outcome_data(ring_id: str, dossier: bytes, outcome: str) -> str:
    body = encode(FIELDS, [sha256(dossier).digest(), ring_id, outcome, True])
    return call_data(f"attest({REQUEST})", [REQUEST],
                     [(SCHEMA_UID, (ZERO, 0, True, b"\0" * 32, body, 0))])


def read_outcome(raw: bytes) -> dict:
    uid, schema, at, _, revoked, _, _, attester, _, body = decode([RECORD], raw)[0]
    if schema != SCHEMA_UID:
        raise SystemExit("That record is not a Trace X outcome.")
    digest, ring_id, outcome, test = decode(FIELDS, body)
    return {"uid": "0x" + uid.hex(), "signed_by": attester, "at": at, "withdrawn": revoked != 0,
            "ring_id": ring_id, "outcome": outcome, "dossier_sha256": digest.hex(), "test_wallet": test}


def send(to: str, data: str) -> dict:
    key = (os.environ.get("TRACEX_VENUE_KEY") or "").strip()
    if not key:
        raise SystemExit("Set TRACEX_VENUE_KEY to a test wallet's key first.")
    me, rpc = Account.from_key(key), chain._rpc
    probe = {"from": me.address, "to": to, "data": data}
    base = int(rpc("eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    tip = 1_500_000_000
    signed = me.sign_transaction({
        "to": to, "data": data, "value": 0, "type": 2, "chainId": chain.CHAIN_ID,
        "nonce": int(rpc("eth_getTransactionCount", [me.address, "pending"]), 16),
        "gas": int(int(rpc("eth_estimateGas", [probe]), 16) * 1.25),
        "maxPriorityFeePerGas": tip, "maxFeePerGas": base * 2 + tip,
    })
    tx = rpc("eth_sendRawTransaction", ["0x" + bytes(signed.raw_transaction).hex()])
    print("sent", chain.EXPLORER + tx)
    for _ in range(40):
        receipt = rpc("eth_getTransactionReceipt", [tx])
        if receipt:
            if receipt["status"] != "0x1":
                raise SystemExit("The transaction failed on the chain.")
            return receipt
        time.sleep(3)
    raise SystemExit("Still waiting. Look the transaction up before sending another.")


def main() -> None:
    todo = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if todo == "register":
            send(REGISTRY, register_data())
            print("schema 0x" + SCHEMA_UID.hex())
        elif todo == "sign":
            with open(sys.argv[3], "rb") as handle:
                receipt = send(EAS, outcome_data(sys.argv[2], handle.read(), sys.argv[4]))
            print("outcome", receipt["logs"][0]["data"])
        elif todo == "read":
            ask = call_data("getAttestation(bytes32)", ["bytes32"], [bytes.fromhex(sys.argv[2][2:])])
            raw = chain._rpc("eth_call", [{"to": EAS, "data": ask}, "latest"])
            print(read_outcome(bytes.fromhex(raw[2:])))
        else:
            print(__doc__)
    except chain.ChainError as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
