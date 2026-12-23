"""Trace X — on-chain anchoring.

A dossier is only evidence if the other side can tell it has not been edited.
This module hashes the exact bytes of a dossier, writes that hash into a
testnet transaction, and reads it back so anyone holding a copy can check it.

Reading uses JSON-RPC over the standard library, so the console verifies an
anchor with no key and no third-party package. Writing needs a signer: the key
comes from the host's environment at runtime. It is never stored in this repo,
never written to disk here, and never shown in the console.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from hashlib import sha256

IST = timezone(timedelta(hours=5, minutes=30))

RPC_URL = os.environ.get("TRACEX_RPC_URL", "https://ethereum-sepolia-rpc.publicnode.com")
CHAIN_ID = int(os.environ.get("TRACEX_CHAIN_ID", "11155111"))
CHAIN_NAME = os.environ.get("TRACEX_CHAIN_NAME", "Sepolia testnet")
EXPLORER = os.environ.get("TRACEX_EXPLORER", "https://sepolia.etherscan.io/tx/")
ANCHOR_KEY = (os.environ.get("TRACEX_ANCHOR_KEY") or "").strip()

# tracex:v1:dossier:<ring>:sha256:<64 hex>:<iso timestamp>
PAYLOAD = re.compile(r"^tracex:(v[0-9]+):dossier:([A-Za-z0-9_-]+):sha256:([0-9a-f]{64}):(.+)$")


class ChainError(RuntimeError):
    """Something stopped a read or a write. The message is safe to show."""


def signer_configured() -> bool:
    return bool(ANCHOR_KEY)


def _rpc(method: str, params: list) -> object:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(
        RPC_URL, data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            out = json.loads(res.read().decode())
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise ChainError("could not reach the chain: %s" % exc) from exc
    if out.get("error"):
        raise ChainError(str(out["error"].get("message") or "the node refused the call"))
    return out.get("result")


def digest_of(text: str) -> str:
    """The SHA-256 of the dossier exactly as published. Same bytes, same hash."""
    return sha256(text.encode("utf-8")).hexdigest()


def payload_for(ring_id: str, digest: str, when: datetime | None = None) -> str:
    stamp = (when or datetime.now(IST)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    return "tracex:v1:dossier:%s:sha256:%s:%s" % (ring_id, digest, stamp)


def parse_payload(text: str) -> dict:
    found = PAYLOAD.match((text or "").strip())
    if not found:
        raise ChainError("this transaction does not carry a Trace X dossier hash")
    return {
        "version": found.group(1),
        "ring_id": found.group(2),
        "digest": found.group(3),
        "stamped_at": found.group(4),
    }


def read_tx(tx_hash: str) -> dict:
    """What the chain says about this transaction, including the payload it carries."""
    tx = _rpc("eth_getTransactionByHash", [tx_hash])
    if not tx:
        raise ChainError("no transaction with that hash on this chain")
    receipt = _rpc("eth_getTransactionReceipt", [tx_hash]) or {}
    raw = (tx.get("input") or "0x")[2:]
    try:
        text = bytes.fromhex(raw).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        raise ChainError("the transaction input is not readable text")
    block = receipt.get("blockNumber")
    status = receipt.get("status")
    return {
        "tx_hash": tx_hash,
        "from": tx.get("from"),
        "block": int(block, 16) if block else None,
        "status": "success" if status == "0x1" else ("failed" if status else None),
        "payload": text,
        "explorer": EXPLORER + tx_hash,
    }


def _signer():
    if not ANCHOR_KEY:
        raise ChainError("no signer is configured on this host, so nothing was written")
    try:
        from eth_account import Account
    except ImportError as exc:
        raise ChainError("the signing library is not installed on this host") from exc
    return Account


def send_anchor(payload: str) -> dict:
    """Sign and broadcast one transaction carrying the payload. Returns its hash."""
    Account = _signer()
    account = Account.from_key(ANCHOR_KEY)
    data = "0x" + payload.encode("utf-8").hex()

    nonce = int(_rpc("eth_getTransactionCount", [account.address, "pending"]), 16)
    block = _rpc("eth_getBlockByNumber", ["latest", False]) or {}
    base = int(block.get("baseFeePerGas") or "0x0", 16)
    try:
        tip = int(_rpc("eth_maxPriorityFeePerGas", []) or "0x3b9aca00", 16)
    except ChainError:
        tip = 1_500_000_000

    probe = {"from": account.address, "to": account.address, "value": "0x0", "data": data}
    try:
        estimate = int(_rpc("eth_estimateGas", [probe]), 16)
    except ChainError:
        estimate = 21000 + 20 * len(payload)
    gas = int(estimate * 1.25) + 1000

    tx = {
        "to": account.address,
        "value": 0,
        "data": data,
        "nonce": nonce,
        "chainId": CHAIN_ID,
        "type": 2,
        "gas": gas,
        "maxPriorityFeePerGas": tip,
        "maxFeePerGas": base * 2 + tip,
    }
    signed = Account.sign_transaction(tx, ANCHOR_KEY)
    raw = getattr(signed, "raw_transaction", None) or getattr(signed, "rawTransaction")
    if isinstance(raw, bytes):
        raw = "0x" + raw.hex()
    if not raw.startswith("0x"):
        raw = "0x" + raw
    sent = _rpc("eth_sendRawTransaction", [raw])
    return {"tx_hash": sent, "from": account.address, "explorer": EXPLORER + str(sent)}
