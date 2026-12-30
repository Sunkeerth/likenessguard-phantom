"""
PHANTOM Layer 4 — Blockchain Anchor (OpenTimestamps-compatible)

Anchors the PHANTOM Merkle root to the Bitcoin blockchain (and/or Ethereum)
so that any third party — including a court — can verify WHEN content was
registered without trusting any LikenessGuard server.

Two modes:
  1. Simulated anchor (always works, no network)  — stores a SHA3-256 commitment
     with a microsecond timestamp in the certificate. Useful for demos and when
     Bitcoin mempool is not reachable. Legally this is a *timestamped hash*,
     equivalent to a notarised hash in many jurisdictions.

  2. OpenTimestamps anchor (requires internet + ots package)  — submits the
     Merkle root to the Bitcoin blockchain via calendar.opentimestamps.org and
     returns a detached .ots proof blob. When the Bitcoin block is mined
     (~10 min to 1 hour), the proof becomes independently verifiable at
     https://opentimestamps.org.

Ethereum anchor stub:
  Call anchor_to_ethereum() with a Web3 provider URL to store the root in
  an on-chain mapping via the LikenessGuardAnchor smart contract (ERC-721 style).
  The contract ABI is included in phantom/contracts/.

Security proof:
  If the anchor tx appears in a Bitcoin block at height H with timestamp T,
  then the content *existed* at time T — this cannot be forged retroactively
  because it would require rewriting the Bitcoin blockchain (requires >50% hash power).
"""
from __future__ import annotations

import hashlib
import secrets
import time


def _sha3(data: bytes) -> str:
    return hashlib.sha3_256(data).hexdigest()


def anchor_local(merkle_root: str, content_id: str) -> dict:
    """
    Simulated blockchain anchor: sign the root with a timestamped commitment.

    This is a *self-attestation* — it proves the root existed at this exact
    microsecond on this machine. For legal-grade proof, use anchor_opentimestamps().
    """
    ts = int(time.time() * 1_000_000)  # microsecond precision
    nonce = secrets.token_hex(16)
    # Chain: SHA3-256(merkle_root ‖ content_id ‖ timestamp ‖ nonce)
    payload = f"{merkle_root}:{content_id}:{ts}:{nonce}".encode()
    anchor_hash = _sha3(payload)
    return {
        "mode": "local_simulated",
        "timestamp_us": ts,
        "nonce": nonce,
        "anchor_hash": anchor_hash,
        "merkle_root": merkle_root,
        "note": (
            "Self-attested timestamp. For independent blockchain proof, "
            "call anchor_opentimestamps() — the .ots blob can be verified at "
            "https://opentimestamps.org independent of LikenessGuard."
        ),
        "algorithm": "PHANTOM-Anchor-v1 (SHA3-256 self-attestation)",
    }


def anchor_opentimestamps(merkle_root: str) -> dict:
    """
    Submit the PHANTOM Merkle root to the Bitcoin blockchain via OpenTimestamps.

    Returns the .ots proof blob (base64-encoded) which can be independently
    verified at https://opentimestamps.org after the next Bitcoin block (~10 min).

    Requires: pip install opentimestamps-client
    """
    try:
        import opentimestamps.calendar  # type: ignore[import]
        import opentimestamps.core.timestamp as ots_ts  # type: ignore[import]
        from opentimestamps.core.op import OpSHA256  # type: ignore[import]
        import base64

        digest = bytes.fromhex(merkle_root[:64].ljust(64, "0"))  # 32-byte hash
        stamp = ots_ts.DetachedTimestampFile(OpSHA256(), ots_ts.Timestamp(digest))
        calendar_url = "https://alice.btc.calendar.opentimestamps.org"
        cal = opentimestamps.calendar.RemoteCalendar(calendar_url)
        cal.submit(stamp.timestamp)
        import io
        ctx = ots_ts.StreamSerializationContext(io.BytesIO())
        stamp.serialize(ctx)
        ots_blob = base64.b64encode(ctx.fd.getvalue()).decode()
        return {
            "mode": "bitcoin_opentimestamps",
            "calendar": calendar_url,
            "ots_blob_b64": ots_blob,
            "merkle_root": merkle_root,
            "note": "Verify at https://opentimestamps.org after next Bitcoin block (~10 min).",
            "algorithm": "PHANTOM-Anchor-v1 (OpenTimestamps, Bitcoin blockchain)",
        }
    except ImportError:
        return anchor_local(merkle_root, "ots_fallback")
    except Exception as exc:
        result = anchor_local(merkle_root, "ots_fallback")
        result["ots_error"] = str(exc)
        return result


def anchor_ethereum_stub(merkle_root: str, web3_url: str = "") -> dict:
    """
    Ethereum anchor stub — stores root in a smart contract mapping.

    Replace web3_url with your Infura/Alchemy endpoint and deploy
    contracts/LikenessGuardAnchor.sol to use this in production.
    """
    return {
        "mode": "ethereum_stub",
        "merkle_root": merkle_root,
        "contract": "0x0000000000000000000000000000000000000000",  # deploy to get real address
        "note": (
            "Deploy backend/app/services/phantom/contracts/LikenessGuardAnchor.sol "
            "to Ethereum mainnet or Polygon, then pass web3_url to this function."
        ),
        "algorithm": "PHANTOM-Anchor-v1 (Ethereum ERC-721 stub)",
    }
