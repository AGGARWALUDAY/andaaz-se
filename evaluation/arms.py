"""Adapters at the model-response and pre-relook boundaries of the evaluation."""
import hashlib
import json
import time

from evaluation.protocol import BaselineCapture, NoAgentCheckpoint, verify_pack


def capture_baseline(pack, client):
    """Call an injected Bedrock client once. An offline test injects a stub client."""
    protocol, fingerprint = verify_pack(pack)
    if client.meta.region_name != protocol["region"]:
        raise ValueError("client region differs from the frozen region")
    retries = client.meta.config.retries or {}
    if retries.get("total_max_attempts") != 1:
        raise ValueError("baseline requires a client configured for one total attempt")
    start = time.monotonic_ns()
    response = client.converse(**pack["request"])
    elapsed = (time.monotonic_ns() - start) // 1_000_000
    return BaselineCapture(protocol_sha256=fingerprint, arm="baseline", elapsed_ms=elapsed,
                           response=response).model_dump()


def capture_no_agent(pack, upstream: bytes):
    """Read the frozen pipeline output at the branch before any agent work."""
    _, fingerprint = verify_pack(pack)
    stage = json.loads(upstream)
    if stage["stage"] != "validated_pre_relook" or stage["protocol_sha256"] != fingerprint:
        raise ValueError("expected the matching validated pre-relook stage")
    return NoAgentCheckpoint.model_validate({
        "arm": "no_agent", "protocol_sha256": fingerprint,
        "pipeline_revision": stage["pipeline_revision"], "relook_enabled": stage["relook_enabled"],
        "relook_calls": stage["relook_calls"], "usage": stage["usage"], "prediction": stage["prediction"],
        "upstream_sha256": hashlib.sha256(upstream).hexdigest(),
    }).model_dump()
