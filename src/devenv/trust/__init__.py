"""Trust via mgtls (env-injected signing identity)."""

from .mgtls import doctor, resolve_mgtls, sign, verify
from .types import SignatureRecord, TrustDoctorReport

__all__ = [
    "SignatureRecord",
    "TrustDoctorReport",
    "doctor",
    "resolve_mgtls",
    "sign",
    "verify",
]
