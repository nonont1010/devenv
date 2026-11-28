# Inventory: Repos & Host Types (public-safe)

Concrete machine names, SSH aliases, and IPs live only in **gitignored** `config/devenv.local.yaml`. This document lists **abstract host types** and GitHub repo applicability.

## Host types

| host_type | Typical role | Capacity pool |
|---|---|---|
| `apple_silicon_workstation` | macOS builds, Parallels Windows ARM, Tart, BSD arm64 QEMU | large |
| `linux_x86_vm_farm` | Ephemeral KVM guests, Windows x64, docker amd64, local-ci | xlarge |
| `linux_rolling_workstation` | Rolling/Omarchy-class native validation | medium |
| `proxmox_control_plane` | Persistent GitLab/registry/K8s/caches | large |

Bind instances in `config/devenv.local.yaml` (`id: apple-ws-01`, …).

## Repo applicability matrix

### Tier A — core substrate

| Repo | Applicability |
|---|---|
| `cvm` | Multi-backend agent sandbox / VM runner |
| `iacforge` | Declarative provision + provider plugin model |
| `lin-devvm` | Multi-distro Linux KVM guests |
| `win-devvm` | Windows (libvirt/Parallels) + FreeBSD/OpenBSD QEMU |
| `gha-vm-runners` | Self-hosted GHA in KVM + `local-ci.sh` |
| `build-tooling` | Host/target catalog locator |
| `mgtls` | PKI / mTLS / SSH CA (secrets via env/vault) |
| `github-manager` (GMAC) | Multi-org repo registry |

### Tier B — deploy / observe

`prox-k8s`, `prov-k8s-proxmox`, `gitlab`, `local-cloning`, `docker-nexus3`, `local-intranet-portal`, `build-tracker`, `PostOffice`, `bilterm`, `identity-disc-vault`, `mad`, `harness` (align with cvm).

### Tier C — quality gates

`flowscope`, `synth`, `security-assurance`, `kaleidoscan`, `secure-code-review`, …

### Accounts surveyed

`bsommers`, `nonont1010`, `nonontic` (+ org peers). Full dated probe notes stay in local inventory / operator notes — not this file.
