"""Component catalog and stack resolution."""

from __future__ import annotations

from devenv.core.errors import DevenvError

DEFAULT_STACK: tuple[str, ...] = ("rust", "go", "java", "python")
OPTIONAL_COMPONENTS: tuple[str, ...] = ("c", "cpp", "csharp", "goose")
ALL_COMPONENTS: tuple[str, ...] = DEFAULT_STACK + OPTIONAL_COMPONENTS


def validate_components(ids: list[str]) -> list[str]:
    """Order-preserving dedupe; unknown ids raise ``invalid_input``."""
    out: list[str] = []
    for raw in ids:
        cid = str(raw).strip().lower()
        if cid not in ALL_COMPONENTS:
            raise DevenvError(
                "invalid_input",
                f"unknown provisioner component {raw!r}; valid: {', '.join(ALL_COMPONENTS)}",
                path="stack",
            )
        if cid not in out:
            out.append(cid)
    return out


def resolve_stack(requested: list[str] | None, config_default: list[str]) -> list[str]:
    """Requested stack, else config default; validated, ordered, deduplicated."""
    chosen = list(requested) if requested else list(config_default or [])
    return validate_components(chosen)
