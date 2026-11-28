# Checklist: Host bootstrap (by host_type)

Concrete SSH targets come from `config/devenv.local.yaml` only.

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

## Cross-cutting

- [ ] `.env` present locally; `scripts/verify.sh --quick` PASS
- [ ] `rg` for private keys / `ghp_` in tracked tree is clean
- [ ] No personal hostnames in `docs/` or `config/devenv.yaml`
