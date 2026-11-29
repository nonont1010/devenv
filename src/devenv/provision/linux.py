"""Linux install plans (apt / pacman / dnf) and execution through a RemoteRunner."""

from __future__ import annotations

import shlex

from devenv.core.errors import DevenvError

from .runner_ssh import SshRemoteRunner
from .stack import validate_components
from .types import ComponentResult, ProvisionReport, RemoteRunner

INSTALL_TIMEOUT_S = 1800
PROBE_TOOLS: dict[str, tuple[str, ...]] = {
    "rust": ("rustc",),
    "go": ("go",),
    "java": ("java",),
    "python": ("uv",),
    "c": ("gcc", "make"),
    "cpp": ("g++", "cmake"),
    "csharp": ("dotnet",),
    "goose": ("goose",),
}
PACKAGES: dict[str, dict[str, list[str]]] = {
    "go": {"pacman": ["go"], "apt": ["golang-go"], "dnf": ["golang"]},
    "java": {
        "pacman": ["jdk21-openjdk"],
        "apt": ["openjdk-21-jdk"],
        "dnf": ["java-21-openjdk-devel"],
    },
    "c": {"pacman": ["base-devel"], "apt": ["build-essential"], "dnf": ["gcc", "make"]},
    "cpp": {
        "pacman": ["base-devel", "cmake"],
        "apt": ["build-essential", "cmake"],
        "dnf": ["gcc", "gcc-c++", "make", "cmake"],
    },
    "csharp": {"pacman": ["dotnet-sdk"], "apt": ["dotnet-sdk-8.0"], "dnf": ["dotnet-sdk-8.0"]},
}
_ARCH_IDS = {"arch", "omarchy", "manjaro", "endeavouros", "cachyos"}
_APT_IDS = {"debian", "ubuntu", "linuxmint", "pop", "raspbian"}
_DNF_IDS = {"fedora", "rhel", "centos", "rocky", "almalinux", "ol"}
_PATH = (
    'export PATH="$HOME/.local/share/mise/shims:$HOME/.cargo/bin:'
    '$HOME/.local/bin:$HOME/sdk/go/bin:$PATH"'
)

RUSTUP = "curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y"
UV = (
    f"{_PATH}; command -v uv >/dev/null 2>&1 || curl -LsSf https://astral.sh/uv/install.sh | sh; "
    "uv python install 3.12"
)
GOOSE = "curl -fsSL https://github.com/block/goose/releases/download/stable/download_cli.sh | CONFIGURE=false bash"

DETECT_SCRIPT = (
    "ID=unknown; ID_LIKE=; "
    "if [ -r /etc/os-release ]; then . /etc/os-release; fi; "
    'printf "%s|%s\\n" "${ID:-unknown}" "${ID_LIKE:-}"'
)


def detect_distro(runner: RemoteRunner) -> tuple[str, str]:
    """Return ``(distro_id, pkg_family)`` via remote /etc/os-release."""
    res = runner.run(["bash", "-lc", DETECT_SCRIPT], timeout_s=60)
    line = (res.stdout.strip().splitlines() or [""])[-1]
    if res.exit_code != 0 or "|" not in line:
        # Fallback: parse KEY=value lines without sourcing.
        raw = runner.run(["bash", "-lc", "cat /etc/os-release 2>/dev/null"], timeout_s=60)
        if raw.exit_code != 0 or not raw.stdout.strip():
            raise DevenvError("dependency_fault", "could not read /etc/os-release on host", retryable=True)
        kv: dict[str, str] = {}
        for ln in raw.stdout.splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, _, v = ln.partition("=")
                kv[k.strip()] = v.strip().strip('"').strip("'")
        line = f"{kv.get('ID', 'unknown')}|{kv.get('ID_LIKE', '')}"
    distro, _, like = line.partition("|")
    ids = {distro.lower(), *like.lower().split()}
    if ids & _ARCH_IDS:
        family = "pacman"
    elif ids & _APT_IDS:
        family = "apt"
    elif ids & _DNF_IDS:
        family = "dnf"
    else:
        raise DevenvError("unsupported_platform", f"unsupported Linux distro: {distro}")
    return ("arch" if distro.lower() == "omarchy" else distro.lower()), family


def pkg_install_script(family: str, pkgs: list[str]) -> str:
    names = " ".join(shlex.quote(p) for p in pkgs)
    sudo = 'if [ "$(id -u)" = 0 ]; then S=; else S="sudo -n"; fi; '
    if family == "pacman":
        return f"{sudo}$S pacman -S --noconfirm --needed {names}"
    if family == "apt":
        env = "env DEBIAN_FRONTEND=noninteractive"
        return f"{sudo}$S {env} apt-get update -y && $S {env} apt-get install -y {names}"
    return f"{sudo}$S dnf install -y {names}"


def plan_component(component: str, family: str) -> list[list[str]]:
    """Install steps (argv lists) for a component on a package family."""
    if component == "rust":
        scripts = [RUSTUP]
    elif component == "python":
        scripts = [UV]
    elif component == "goose":
        scripts = [f"{_PATH}; {GOOSE}"]
    elif component == "go":
        # Prefer user-space mise when present (no passwordless sudo required).
        scripts = [
            f"{_PATH}; if command -v mise >/dev/null 2>&1; then "
            "mise install go@latest && mise use -g go@latest; "
            f"else {pkg_install_script(family, PACKAGES['go'][family])}; fi"
        ]
    elif component == "cpp":
        scripts = [
            f"{_PATH}; if command -v mise >/dev/null 2>&1; then "
            "mise install cmake@latest && mise use -g cmake@latest; "
            f"fi; {pkg_install_script(family, PACKAGES['cpp'][family])}"
        ]
    elif component in PACKAGES:
        scripts = [pkg_install_script(family, PACKAGES[component][family])]
    else:  # pragma: no cover - validated upstream
        raise DevenvError("invalid_input", f"unknown component {component!r}", path="stack")
    return [["bash", "-lc", s] for s in scripts]


def _describe(steps: list[list[str]]) -> str:
    return "; ".join(s[-1] for s in steps)


def _probe(runner: RemoteRunner, component: str) -> bool:
    return all(runner.which_remote(t) for t in PROBE_TOOLS[component])


def _tail(res) -> str:
    text = (res.stderr or res.stdout or "").strip()
    return f"exit {res.exit_code}: {text[-300:]}" if text else f"exit {res.exit_code}"


def execute_component(
    runner: RemoteRunner, component: str, family: str, *, dry_run: bool, force: bool
) -> ComponentResult:
    if not force and _probe(runner, component):
        return ComponentResult(component, "skipped", "already installed")
    steps = plan_component(component, family)
    if dry_run:
        return ComponentResult(component, "planned", _describe(steps))
    for step in steps:
        res = runner.run(step, timeout_s=INSTALL_TIMEOUT_S)
        if res.exit_code != 0:
            return ComponentResult(component, "failed", _tail(res))
    detail = "installed"
    if component == "rust":
        detail += "; add $HOME/.cargo/bin to PATH"
    elif component == "python":
        detail += "; add $HOME/.local/bin to PATH"
    return ComponentResult(component, "ok", detail)


def provision_host(
    host,
    *,
    stack: list[str],
    dry_run: bool = False,
    force: bool = False,
    runner: RemoteRunner | None = None,
) -> ProvisionReport:
    """Provision a Linux host. Component failures are reported, never raised."""
    if host.os_family != "linux":
        raise DevenvError(
            "unsupported_platform",
            f"provision.host supports linux only (host {host.id} is {host.os_family})",
        )
    components = validate_components(list(stack))
    runner = runner or SshRemoteRunner(host)
    distro, family = detect_distro(runner)
    report = ProvisionReport(host.id, host.os_family, distro, components, dry_run)
    for comp in components:
        report.components.append(execute_component(runner, comp, family, dry_run=dry_run, force=force))
    return report
