# Checklist: Host bootstrap (by host_type)

**Goal:** bind concrete machines to committed `host_types` without putting personal hostnames or secrets in git.

## 0. One-time setup (every lab)

- [ ] Copy [`config/devenv.local.yaml.example`](../../../config/devenv.local.yaml.example) → `config/devenv.local.yaml` (already gitignored)
- [ ] Edit hosts / `reach.ssh` / `tooling_paths` for your lab (use `~/.ssh/config` aliases)
- [ ] Copy [`.env.example`](../../../.env.example) → `.env` (or export the same names); leave values out of git
- [ ] `uv sync --extra dev --extra ui`
- [ ] `scripts/verify.sh --quick` → `PASS …`
- [ ] Confirm local file is untracked: `git check-ignore -v config/devenv.local.yaml`
- [ ] `rg` for private keys / `ghp_` in tracked tree is clean
- [ ] No personal hostnames in `docs/` or `config/devenv.yaml`

Concrete SSH targets come from `config/devenv.local.yaml` only. Operator guide: [`docs/user/bootstrap.md`](../../../docs/user/bootstrap.md).

## `apple_silicon_workstation`

- [ ] Entry in `devenv.local.yaml` with `host_type: apple_silicon_workstation`
- [ ] `DEVENV_*_ROOT` / tooling paths for win-devvm, cvm, tart
- [ ] Parallels Windows ARM driven via win-devvm `vm.sh` (not raw prlctl)
- [ ] Tart images available or documented pull
- [ ] BSD `bsd-vm.sh` SSH smoke (arm64)
- [ ] Signing: accept missing Developer ID or set `DEVENV_SIGNING_IDENTITY`

## `linux_x86_vm_farm`

- [ ] Local inventory entry; KVM/`virsh` session works
- [ ] lin-devvm / win-devvm / gha-vm-runners / cvm checkouts via env paths
- [ ] Docker and/or Podman; doctor green for docker driver
- [ ] `local-ci.sh` smoke against a small repo

## `linux_rolling_workstation`

- [ ] SSH trust from farm/workstation keys
- [ ] Probe saved locally (not committed with personal hostname if publishing)
- [ ] Role: rolling validation and/or light runners

## `proxmox_control_plane`

- [ ] Automation access via SSH or API token **from env**
- [ ] Plan VMs: git mirror, OCI registry, caches, kube
- [ ] `DEVENV_KUBECONFIG` points outside the repo
- [ ] LAN-only management plane

## Live system matrix (optional)

- [ ] `DEVENV_SYSTEM=1` for opt-in live cells under `tests/system/`
- [ ] `scripts/verify.sh --tier system` — offline dry-run always; live cells skip with reasons unless lab tools are present
