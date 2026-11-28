"""Typed errors; codes mirror contracts/envelope.schema.json."""

from __future__ import annotations

ERROR_CODES = frozenset(
    {
        "invalid_input",
        "unknown_host",
        "unknown_target",
        "unknown_orchestrator",
        "unsupported_platform",
        "missing_tool",
        "dependency_fault",
        "timeout",
        "authz",
        "partial_state",
        "internal",
    }
)

# Process exit codes per error code (all within the schema's 1..255).
EXIT_CODES = {
    "invalid_input": 2,
    "unknown_host": 3,
    "unknown_target": 4,
    "unknown_orchestrator": 5,
    "unsupported_platform": 6,
    "missing_tool": 7,
    "dependency_fault": 8,
    "timeout": 9,
    "authz": 10,
    "partial_state": 11,
    "internal": 70,
}


class DevenvError(Exception):
    """A typed, envelope-serialisable failure. Messages must never contain secret values."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        path: str | None = None,
        retryable: bool = False,
    ) -> None:
        if code not in ERROR_CODES:
            raise ValueError(f"unknown error code: {code!r}")
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path
        self.retryable = retryable

    @property
    def exit_code(self) -> int:
        return EXIT_CODES[self.code]

    def to_dict(self) -> dict:
        d: dict = {"code": self.code, "message": self.message}
        if self.path:
            d["path"] = self.path
        d["retryable"] = self.retryable
        return d
