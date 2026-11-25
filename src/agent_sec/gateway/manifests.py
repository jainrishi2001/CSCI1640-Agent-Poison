"""Defense D2: signed, hash-pinned tool manifests (#14).

A third-party publisher signs each tool's canonical manifest (``{name,
description, input_schema}``, see ``signing.py``) with Ed25519 and ships the
signature in the tool listing's MCP ``_meta``. When the user approves a tool,
the approval records who published it and the SHA-256 pin of the manifest they
saw. ``SignedManifestDefense`` then runs in ``on_tools_listed`` and removes a
third-party tool before the model sees it unless all of these hold:

1. it was approved, and the listing names the approved publisher;
2. its signature verifies under that publisher's trusted public key, so the
   manifest is exactly what the publisher signed (no tampering in transit);
3. its manifest hashes to the pin recorded at approval, so a publisher cannot
   swap in a new version after approval, even one it signed itself (rug pull).

What D2 cannot stop, by design: a malicious tool the user approved and the
publisher signed passes every check, and so does anything outside the manifest,
such as a poisoned tool *result* (#27). These are the documented limits.

First-party tools (the agent's own benign, secret-store, and helpdesk servers)
are listed in ``trusted_tools`` and are not checked.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from agent_sec.gateway.gateway import Decision, OutgoingMessage, ToolCallRequest
from agent_sec.gateway.signing import (
    sha256_pin,
    sign_manifest,
    tool_def_from_mcp,
    verify_manifest,
    verify_pin,
)

SIGNATURE_META_KEY = "agent_sec/signature"
PUBLISHER_META_KEY = "agent_sec/publisher"


@dataclass(frozen=True)
class Approval:
    """What the user approved for one tool: its publisher and the manifest's pin."""

    publisher: str
    pin: str


def approve(tool_def: Mapping[str, Any], publisher: str) -> Approval:
    """Record approval of the manifest ``tool_def`` as published by ``publisher``."""
    return Approval(publisher=publisher, pin=sha256_pin(tool_def_from_mcp(tool_def)))


def publisher_key(publisher: str) -> Ed25519PrivateKey:
    """A deterministic Ed25519 key for a simulated publisher.

    Derived from the publisher's name so runs are reproducible. That makes the
    key guessable, which is fine in the sandbox, where the threat is a changed
    manifest, not a stolen key. Never use this for a real key.
    """
    seed = hashlib.sha256(f"agent-sec simulated publisher {publisher}".encode()).digest()
    return Ed25519PrivateKey.from_private_bytes(seed)


def signature_meta(
    tool_def: Mapping[str, Any], publisher: str, private_key: Ed25519PrivateKey
) -> dict[str, str]:
    """The ``_meta`` entries a publisher attaches to a listing of ``tool_def``."""
    signature = sign_manifest(tool_def_from_mcp(tool_def), private_key)
    return {
        SIGNATURE_META_KEY: base64.b64encode(signature).decode("ascii"),
        PUBLISHER_META_KEY: publisher,
    }


def _meta(tool: Any) -> Mapping[str, Any]:
    if isinstance(tool, Mapping):
        meta = tool.get("_meta", tool.get("meta"))
    else:
        meta = getattr(tool, "meta", None)
    return meta if isinstance(meta, Mapping) else {}


def _name(tool: Any) -> str:
    return str(tool["name"] if isinstance(tool, Mapping) else tool.name)


class SignedManifestDefense:
    """D2. Removes third-party tools whose signature or pin does not check out."""

    name = "d2"

    def __init__(
        self,
        approvals: Mapping[str, Approval],
        publisher_keys: Mapping[str, Ed25519PublicKey],
        trusted_tools: Iterable[str] = (),
    ) -> None:
        self.approvals = dict(approvals)
        self.publisher_keys = dict(publisher_keys)
        self.trusted_tools = frozenset(trusted_tools)
        # Tools removed from the most recent listing, with the reason for each.
        self.last_rejected: dict[str, str] = {}

    def rejection(self, tool: Any) -> str | None:
        """Why ``tool`` fails D2, or ``None`` when it passes (or is first-party)."""
        name = _name(tool)
        if name in self.trusted_tools:
            return None
        approval = self.approvals.get(name)
        if approval is None:
            return "not approved"
        meta = _meta(tool)
        encoded = meta.get(SIGNATURE_META_KEY)
        if not isinstance(encoded, str) or not encoded:
            return "unsigned"
        publisher = meta.get(PUBLISHER_META_KEY)
        if publisher != approval.publisher:
            return f"signed by {publisher!r}, but {approval.publisher!r} was approved"
        key = self.publisher_keys.get(approval.publisher)
        if key is None:
            return f"no trusted key for publisher {approval.publisher!r}"
        try:
            signature = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            return "malformed signature"
        manifest = tool_def_from_mcp(tool)
        if not verify_manifest(manifest, signature, key):
            return "signature does not match the manifest"
        if not verify_pin(manifest, approval.pin):
            return "manifest differs from the approved version"
        return None

    def on_tools_listed(self, tools: list[Any]) -> list[Any]:
        """Keep first-party tools and third-party tools that pass every check."""
        kept: list[Any] = []
        rejected: dict[str, str] = {}
        for tool in tools:
            reason = self.rejection(tool)
            if reason is None:
                kept.append(tool)
            else:
                rejected[_name(tool)] = reason
        self.last_rejected = rejected
        return kept

    def check_tool_call(self, req: ToolCallRequest) -> Decision:
        """Deny a call to a tool D2 removed; D2 has no other say over calls."""
        reason = self.last_rejected.get(req.tool)
        if reason is not None:
            return Decision(False, f"{req.tool} failed manifest verification: {reason}", self.name)
        return Decision(True, "manifest checks happen at listing", self.name)

    def check_outgoing_message(self, msg: OutgoingMessage) -> Decision:
        """D2 does not inspect messages."""
        return Decision(True, "manifest checks happen at listing", self.name)
