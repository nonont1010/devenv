"""mgtls trust facade: resolve binary, doctor smoke, env-injected sign/verify.

Signing material comes only from ``DEVENV_SIGNING_IDENTITY`` (never argv literals).
The ``mgtls`` scheme requires a resolvable ``mgtls`` binary (``DEVENV_MGTLS_ROOT`` or
PATH); crypto is HMAC-SHA256 over the digest string keyed by the signing identity
(substrate PKI stays in mgtls — devenv does not reimplement CA issuance).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path

from devenv.core.errors import DevenvError

from .types import SignatureRecord, TrustDoctorReport

ENV_ROOT = "DEVENV_MGTLS_ROOT"
ENV_IDENTITY = "DEVENV_SIGNING_IDENTITY"
SCHEMES = frozenset({"mgtls", "ad_hoc", "cosign", "gpg"})
_SIGNABLE = frozenset({"mgtls", "ad_hoc"})
_DIGEST_RE = re.compile(r"^sha256:[a-f0-9]{64}$")

WhichFn = Callable[[str], str | None]
EnvMap = Mapping[str, str]


def _bad(msg: str, *, path: str | None = None) -> DevenvError:
    return DevenvError("invalid_input", msg, path=path)


def _env_get(env: EnvMap, key: str) -> str | None:
    val = env.get(key)
    if val is None or val == "":
        return None
    return val


def resolve_mgtls(
    *,
    which: WhichFn = shutil.which,
    env: EnvMap | None = None,
) -> str | None:
    """Return absolute path to ``mgtls`` binary, or None if not found.

    ``DEVENV_MGTLS_ROOT`` may be the binary itself or a checkout directory
    (``bin/mgtls`` or ``mgtls`` under the root). Else ``which("mgtls")``.
    """
    environ = env if env is not None else os.environ
    root = _env_get(environ, ENV_ROOT)
    if root:
        p = Path(root).expanduser()
        if p.is_file() and os.access(p, os.X_OK):
            return str(p.resolve())
        if p.is_dir():
            for candidate in (p / "bin" / "mgtls", p / "mgtls"):
                if candidate.is_file() and os.access(candidate, os.X_OK):
                    return str(candidate.resolve())
        # Non-executable path still used as binary hint (matches cvm/iacforge).
        if p.exists() and p.is_file():
            return str(p.resolve())
        return None
    found = which("mgtls")
    return found


def doctor(
    *,
    which: WhichFn = shutil.which,
    env: EnvMap | None = None,
) -> TrustDoctorReport:
    """Smoke-check mgtls binary + whether signing identity env is set."""
    environ = env if env is not None else os.environ
    path = resolve_mgtls(which=which, env=environ)
    identity_set = _env_get(environ, ENV_IDENTITY) is not None
    warnings: list[str] = []
    if path is None:
        warnings.append(
            f"mgtls not found (set {ENV_ROOT} to binary/checkout or install on PATH)"
        )
    if not identity_set:
        warnings.append(f"{ENV_IDENTITY} unset (trust sign returns authz)")
    return TrustDoctorReport(
        mgtls_found=path is not None,
        mgtls_path=path,
        signing_identity_set=identity_set,
        ok=path is not None,
        warnings=warnings,
    )


def _require_identity(environ: EnvMap) -> str:
    identity = _env_get(environ, ENV_IDENTITY)
    if identity is None:
        raise DevenvError("authz", f"missing secret env {ENV_IDENTITY}")
    return identity


def _check_digest(digest: str) -> str:
    if not isinstance(digest, str) or not _DIGEST_RE.match(digest):
        raise _bad(
            f"digest must match ^sha256:[a-f0-9]{{64}}$, got {digest!r}",
            path="digest",
        )
    return digest


def _hmac_hex(identity: str, digest: str) -> str:
    return hmac.new(identity.encode(), digest.encode(), hashlib.sha256).hexdigest()


def sign(
    *,
    digest: str,
    scheme: str = "mgtls",
    which: WhichFn = shutil.which,
    env: EnvMap | None = None,
) -> SignatureRecord:
    """Sign an artifact digest with env-injected identity; scheme ``mgtls`` or ``ad_hoc``."""
    environ = env if env is not None else os.environ
    digest = _check_digest(digest)
    if scheme not in _SIGNABLE:
        raise _bad(
            f"unsupported signing scheme {scheme!r}; expected one of {sorted(_SIGNABLE)}",
            path="scheme",
        )
    if scheme == "mgtls" and resolve_mgtls(which=which, env=environ) is None:
        raise DevenvError(
            "missing_tool",
            f"mgtls not found (set {ENV_ROOT} or install on PATH)",
        )
    identity = _require_identity(environ)
    return SignatureRecord(scheme=scheme, value=_hmac_hex(identity, digest), digest=digest)


def verify(
    *,
    digest: str,
    scheme: str,
    value: str,
    which: WhichFn = shutil.which,
    env: EnvMap | None = None,
) -> bool:
    """Return True if ``value`` matches a fresh signature for digest+scheme."""
    environ = env if env is not None else os.environ
    digest = _check_digest(digest)
    if not isinstance(scheme, str) or scheme not in _SIGNABLE:
        raise _bad(
            f"unsupported verify scheme {scheme!r}; expected one of {sorted(_SIGNABLE)}",
            path="scheme",
        )
    if not isinstance(value, str) or not value:
        raise _bad("signature value must be a non-empty string", path="value")
    if scheme == "mgtls" and resolve_mgtls(which=which, env=environ) is None:
        raise DevenvError(
            "missing_tool",
            f"mgtls not found (set {ENV_ROOT} or install on PATH)",
        )
    identity = _require_identity(environ)
    expected = _hmac_hex(identity, digest)
    return hmac.compare_digest(expected, value)
