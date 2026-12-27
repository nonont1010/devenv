"""Build and query the lab discovery catalog (ADR 0003).

Catalog payloads never embed secrets — only env **names**, URLs, and placeholders
(``LAB_HOST``, ``127.0.0.1``).
"""

from __future__ import annotations

from ..core.envelope import utc_now_iso
from ..core.errors import DevenvError
from .types import CatalogEntry, CatalogSnapshot

__all__ = ["default_catalog", "list_entries", "get_entry"]

API_VERSION = "devenv.lab_catalog/v1"

_NOTES = [
    "No secrets in catalog payloads — env names and URLs only (ADR 0003).",
    "Loopback may stay token-optional; LAN bind requires DEVENV_LAB_TOKEN.",
    "Authenticated LAN MCP/HTTP (option B): devenv-lan on :8791; streamable /mcp; read-only unless opted in.",
]


def _strip_base(base_url: str | None) -> str | None:
    if base_url is None:
        return None
    if not isinstance(base_url, str) or not base_url.strip():
        raise DevenvError(
            "invalid_input",
            "base_url must be a non-empty string when provided",
            path="base_url",
        )
    return base_url.rstrip("/")


def _lan_http_base(base: str | None) -> str:
    """Public base for devenv-lan (:8791). Swap catalog :8790 when that was passed as base_url."""
    if base is None:
        return "http://127.0.0.1:8791"
    if base.endswith(":8790"):
        return f"{base[:-5]}:8791"
    return base


def default_catalog(*, base_url: str | None = None) -> CatalogSnapshot:
    """Build the lab catalog. *base_url* is an optional public HTTP base (no trailing slash)."""
    base = _strip_base(base_url)
    http_default = "http://127.0.0.1:8787"
    http_base = base or http_default
    catalog_default = "http://127.0.0.1:8790"
    catalog_base = base or catalog_default
    lan_base = _lan_http_base(base)

    entries: list[CatalogEntry] = [
        CatalogEntry(
            id="devenv.mcp.stdio",
            kind="mcp_stdio",
            title="devenv MCP (stdio)",
            summary="Local stdio MCP server exposing devenv dispatch tools.",
            status="available",
            how_to_connect={
                "transport": "stdio",
                "command": "python -m devenv.surfaces.mcp_server",
                "argv": ["python", "-m", "devenv.surfaces.mcp_server"],
            },
            tools=[
                "devenv_hosts_list",
                "devenv_targets_list",
                "devenv_doctor",
                "devenv_registry_publish",
                "devenv_registry_pull",
                "devenv_trust_doctor",
                "devenv_pipeline_run",
                "devenv_lab_catalog",
                "devenv_lab_catalog_get",
            ],
            tags=["mcp", "stdio", "local"],
        ),
        CatalogEntry(
            id="devenv.http.local",
            kind="http_api",
            title="devenv HTTP API (loopback)",
            summary="Local HTTP API via devenv-serve (loopback; unauthenticated).",
            status="available",
            how_to_connect={
                "transport": "http",
                "command": "devenv-serve",
                "bind": "127.0.0.1",
                "default_port": 8787,
                "base_url": http_base,
                "health_url": f"{http_base}/api/health",
            },
            tools=[],
            tags=["http", "local", "loopback"],
        ),
        CatalogEntry(
            id="devenv.registry",
            kind="capability",
            title="Artifact registry",
            summary="Publish and pull content-addressed artifacts (local FS backend).",
            status="available",
            how_to_connect={
                "cli": ["devenv registry publish", "devenv registry pull"],
                "mcp_tools": ["devenv_registry_publish", "devenv_registry_pull"],
                "token_env": "DEVENV_REGISTRY_TOKEN",
            },
            tools=["devenv_registry_publish", "devenv_registry_pull"],
            tags=["registry", "capability"],
        ),
        CatalogEntry(
            id="devenv.trust",
            kind="capability",
            title="Trust / signing (mgtls)",
            summary="Sign and verify artifact digests via env-injected signing identity.",
            status="available",
            how_to_connect={
                "cli": ["devenv trust doctor", "devenv trust sign", "devenv trust verify"],
                "mcp_tools": [
                    "devenv_trust_doctor",
                    "devenv_trust_sign",
                    "devenv_trust_verify",
                ],
                "signing_identity_env": "DEVENV_SIGNING_IDENTITY",
                "mgtls_root_env": "DEVENV_MGTLS_ROOT",
            },
            tools=["devenv_trust_doctor", "devenv_trust_sign", "devenv_trust_verify"],
            tags=["trust", "capability", "mgtls"],
        ),
        CatalogEntry(
            id="devenv.pipeline",
            kind="capability",
            title="Pipeline runner",
            summary="Run PipelineSpec YAML with verify.sh-gated stages.",
            status="available",
            how_to_connect={
                "cli": ["devenv pipeline run", "devenv pipeline status"],
                "mcp_tools": ["devenv_pipeline_run", "devenv_pipeline_status"],
            },
            tools=["devenv_pipeline_run", "devenv_pipeline_status"],
            tags=["pipeline", "capability"],
        ),
        CatalogEntry(
            id="devenv.mcp.lan",
            kind="mcp_http",
            title="devenv MCP (LAN)",
            summary=(
                "Authenticated LAN MCP/HTTP control plane (ADR 0003 option B): "
                "full COMMANDS via POST /api/command and streamable MCP at /mcp; "
                "Bearer DEVENV_LAB_TOKEN off-loopback."
            ),
            status="available",
            how_to_connect={
                "transport": "lan_mcp",
                "command": "devenv-lan",
                "host_placeholder": "LAB_HOST",
                "bind": "127.0.0.1",
                "default_port": 8791,
                "base_url": lan_base,
                "health_url": f"{lan_base}/api/health",
                "tools_url": f"{lan_base}/api/tools",
                "command_url": f"{lan_base}/api/command",
                "mcp_url": f"{lan_base}/mcp",
                "auth": {"type": "bearer", "token_env": "DEVENV_LAB_TOKEN"},
                "note": (
                    "Same Bearer/bind rules as devenv-lab-catalog; "
                    "POST /mcp accepts JSON-RPC (JSON or SSE)."
                ),
                "catalog_http": {
                    "command": "devenv-lab-catalog",
                    "default_port": 8790,
                    "base_url": catalog_base,
                    "health_url": f"{catalog_base}/lab/health",
                    "catalog_url": f"{catalog_base}/lab/catalog",
                },
            },
            tools=[],
            tags=["mcp", "lan", "http", "adr-0003"],
        ),
    ]

    return CatalogSnapshot(
        api_version=API_VERSION,
        generated_at=utc_now_iso(),
        entries=entries,
        notes=list(_NOTES),
    )


def list_entries(
    *,
    base_url: str | None = None,
    kind: str | None = None,
    status: str | None = None,
    tag: str | None = None,
    catalog: CatalogSnapshot | None = None,
) -> list[CatalogEntry]:
    """Return catalog entries, optionally filtered by kind/status/tag."""
    snap = catalog if catalog is not None else default_catalog(base_url=base_url)
    out = list(snap.entries)
    if kind is not None:
        if not isinstance(kind, str) or not kind:
            raise DevenvError("invalid_input", "kind must be a non-empty string", path="kind")
        out = [e for e in out if e.kind == kind]
    if status is not None:
        if not isinstance(status, str) or not status:
            raise DevenvError(
                "invalid_input", "status must be a non-empty string", path="status"
            )
        out = [e for e in out if e.status == status]
    if tag is not None:
        if not isinstance(tag, str) or not tag:
            raise DevenvError("invalid_input", "tag must be a non-empty string", path="tag")
        out = [e for e in out if tag in e.tags]
    return out


def get_entry(
    entry_id: str,
    *,
    base_url: str | None = None,
    catalog: CatalogSnapshot | None = None,
) -> CatalogEntry:
    """Return one catalog entry by id; raise ``DevenvError`` if unknown or invalid."""
    if not isinstance(entry_id, str) or not entry_id:
        raise DevenvError(
            "invalid_input",
            "missing or invalid argument: entry_id",
            path="entry_id",
        )
    snap = catalog if catalog is not None else default_catalog(base_url=base_url)
    for entry in snap.entries:
        if entry.id == entry_id:
            return entry
    raise DevenvError(
        "invalid_input",
        f"unknown catalog entry: {entry_id!r}",
        path="entry_id",
    )
