# Configuration & Secrets

> **Status note:** Parts of this page describe planned features (`build`, `test`, registry, `manage logs|exec`, keychain/vault). Pipeline runner is built — [pipelines](pipelines.md). See [Purpose → maturity](../purpose.md#maturity-at-a-glance) and the [user manual](../usermanual/README.md) for what is built.

`devenv` separates **portable, public-safe architecture definitions** from **private lab bindings and runtime credentials**. This ensures the repository can be hosted publicly on GitHub without leaking machine names, network addresses, or secrets.

---

## 1. Configuration Layering & Merge Precedence

```mermaid
flowchart TB
    BASE["1. config/devenv.yaml<br/>(Committed — public-safe)<br/>host_types · targets · capacity ·<br/>task_profiles · secret_refs (names) · policy"]
    LOCAL["2. config/devenv.local.yaml<br/>(Gitignored — machine-specific)<br/>concrete hosts · SSH reach ·<br/>hardware pools · local tooling paths"]
    ENV["3. Process Environment / Keychain / Vault<br/>(Runtime only — never on disk in repo)<br/>GITHUB_TOKEN · DEVENV_* · tool roots"]

    MERGE["Config Merger &<br/>Strict Schema Validator"]
    CHECK{"Contains inline<br/>secret literals?"}
    FAIL["Reject: invalid_input<br/>(TC-SEC-02)"]
    READY["Effective Runtime LabConfig"]

    BASE --> MERGE
    LOCAL -. "optional overlay" .-> MERGE
    ENV -. "runtime resolution" .-> READY
    MERGE --> CHECK
    CHECK -- "Yes" --> FAIL
    CHECK -- "No" --> READY
```

| File / Source | Committed to Git? | Purpose | Behavior When Missing |
|---|---|---|---|
| `config/devenv.yaml` | **Yes** | Shared `host_types`, seed `targets`, `capacity` catalog, `task_profiles`, `secret_refs` (names only), logical `tooling` refs, and security `policy` | Fatal config load error |
| `config/devenv.local.yaml` | **No** (`.gitignore`) | Concrete `hosts` array (`HostRecord`), SSH targets, RAM/CPU pools, local checkout paths, optional cloud SKU overrides | `devenv doctor` warns; start from [`devenv.local.yaml.example`](../../config/devenv.local.yaml.example); offline tests use `tests/fixtures/` |
| `.env` / shell exports | **No** (`.gitignore`) | Runtime values for env vars declared in `secret_refs` and `tooling` | Commands needing a missing secret return typed `authz` or `missing_tool` |
| `.env.example` | **Yes** | Empty placeholder template documenting all expected environment variable names | Reference template only |

---

## 2. Anatomy of `config/devenv.yaml`

The committed configuration declares `apiVersion: devenv/v1` and `kind: LabConfig` with seven top-level `spec` sections:

| Section | Contents | Public-Safety Rule |
|---|---|---|
| `spec.secret_refs` | Logical secret names mapped to `env` or `path_env` variable names | **Names only** — never values |
| `spec.host_types` | Abstract host classes (`apple_silicon_workstation`, `linux_x86_vm_farm`, `linux_rolling_workstation`, `proxmox_control_plane`) | No personal hostnames or IPs |
| `spec.targets` | Seed `BuildTarget` entries referencing `preferred_host_types` | Never hardcode concrete host IDs |
| `spec.capacity` | `CapacityProfile` resource floors (`nano` through `gpu_large`) + AWS/Azure/GCP SKU examples | Portable guidance catalog |
| `spec.task_profiles` | Mapping from workload profile (e.g., `unit_fast`) to `CapacityProfile` (e.g., `micro`) | Smallest-fit defaults |
| `spec.tooling` | Logical tool names (`cvm`, `lin_devvm`, `win_devvm`, `gha_vm_runners`, `build_tooling`, `iacforge`, `mgtls`) mapped to `path_env` | Env var names only; local paths overridden in `devenv.local.yaml` |
| `spec.policy` | Global guardrails (`secrets_in_repo: forbid`, `self_hosted_runners: private_repos_only`, `inject_secrets: environment_only`) | Enforced by validator & tests |

---

## 3. Writing `config/devenv.local.yaml`

Your local overlay binds abstract `host_types` to concrete `HostRecord` entries validated against [`host.schema.json`](../../spec/01-software-dev-environment/contracts/host.schema.json):

```yaml
apiVersion: devenv/v1
kind: LabConfig
metadata:
  name: my-local-lab

spec:
  hosts:
    - id: linux-farm-01              # pattern: ^[a-z][a-z0-9-]{0,31}$
      host_type: linux_x86_vm_farm
      display_name: Primary Linux VM Farm
      os_family: linux
      os_name: Ubuntu 24.04 LTS
      arch: amd64
      ram_gib: 128
      cpu_threads: 32
      capacity_pool: xlarge
      roles: [vm_farm, cache]
      reach:
        ssh: local                   # "local" or SSH alias from ~/.ssh/config
      capabilities:
        hypervisors: [libvirt, qemu]
        container_engines: [docker, podman]
        orchestrators: [local_fs, docker, libvirt, qemu_bsd, cvm, iacforge, kubernetes]
        toolchains: [python3, cargo, go, gcc]
      labels:
        tier: primary

    - id: proxmox-01
      host_type: proxmox_control_plane
      os_family: proxmox
      arch: amd64
      ram_gib: 64
      cpu_threads: 16
      capacity_pool: large
      roles: [control_plane, registry, k8s_control, cache]
      reach:
        ssh: proxmox-01
      capabilities:
        hypervisors: [proxmox]
        container_engines: [docker]
        orchestrators: [proxmox, kubernetes, local_fs, iacforge, docker]

  # Optional: override tooling paths directly instead of setting DEVENV_*_ROOT env vars
  tooling:
    cvm: { path: /home/operator/src/cvm }
    iacforge: { path: /home/operator/src/iacforge }
    lin_devvm: { path: /home/operator/src/lin-devvm }
    win_devvm: { path: /home/operator/src/win-devvm }
```

### Required `HostRecord` Fields

Every entry under `spec.hosts` must define:
- `id`: Unique local inventory ID (`^[a-z][a-z0-9-]{0,31}$`); does not need to match DNS.
- `host_type`: One of `apple_silicon_workstation`, `linux_x86_vm_farm`, `linux_rolling_workstation`, `proxmox_control_plane`.
- `os_family`: `macos`, `linux`, `windows`, `freebsd`, `openbsd`, or `proxmox`.
- `arch`: `amd64` or `arm64`.
- `roles`: At least one role (`workstation`, `vm_farm`, `apple_ci`, `control_plane`, `cache`, `registry`, `k8s_control`, `rolling_linux`).
- `reach.ssh`: `"local"` or an SSH destination/alias (optional `portal_url`, `tailscale`).
- `capabilities`: `hypervisors`, `container_engines`, and `orchestrators` lists.

---

## 4. Environment Variables (`.env.example`)

`.env.example` documents every environment variable consumed by the default configuration:

| Variable Name | `config/devenv.yaml` Binding | Purpose |
|---|---|---|
| `GITHUB_TOKEN` | `secret_refs.github_token.env` | GitHub API / clone / release auth |
| `GH_TOKEN` | Runtime fallback for `github_token` | Alternative GitHub CLI token env var |
| `DEVENV_REGISTRY_TOKEN` | `secret_refs.registry_token.env` | OCI / artifact registry push & pull auth |
| `DEVENV_SSH_KEY_PATH` | `secret_refs.ssh_key_path.path_env` | Path to local SSH private key outside the repo |
| `DEVENV_KUBECONFIG` | `secret_refs.kubeconfig_path.path_env` | Path to local kubeconfig file outside the repo (e.g., `~/.config/devenv/kubeconfig`) |
| `DEVENV_SIGNING_IDENTITY` | `secret_refs.signing_identity.env` | Code signing identity (optional; empty = ad-hoc or skip notarize) |
| `DEVENV_CVM_ROOT` | `tooling.cvm.path_env` | Local checkout path for `cvm` |
| `DEVENV_LIN_DEVVM_ROOT` | `tooling.lin_devvm.path_env` | Local checkout path for `lin-devvm` |
| `DEVENV_WIN_DEVVM_ROOT` | `tooling.win_devvm.path_env` | Local checkout path for `win-devvm` |
| `DEVENV_GHA_VM_RUNNERS_ROOT` | `tooling.gha_vm_runners.path_env` | Local checkout path for `gha-vm-runners` |
| `DEVENV_BUILD_TOOLING_ROOT` | `tooling.build_tooling.path_env` | Local checkout path for `build-tooling` |
| `DEVENV_IACFORGE_ROOT` | `tooling.iacforge.path_env` | Local checkout path for `iacforge` |
| `DEVENV_MGTLS_ROOT` | `tooling.mgtls.path_env` | Local checkout path for `mgtls` |

---

## 5. `secret_refs` Resolution & Security Rules

### Resolution Order

When a command or pipeline stage references a logical secret (e.g., `secret_refs: [registry_token]`):

1. **Process environment:** Read the env var named in `env` (or read the file referenced by `path_env`).
2. **Optional OS keychain:** Query the platform keychain if `keychain: true` is declared on the reference ([setup](../usermanual/02-configuration-and-secrets.md#os-keychain)).
3. **Optional vault broker:** Request an ephemeral in-memory secret or session via `identity-disc-vault` / `cvm --vault` for guest jobs.
4. **Typed failure:** If unresolved, return `authz` or `missing_tool` (non-zero exit code). `devenv` **never** prompts to write secrets into the repository.

### Allowed vs. Forbidden Patterns

| Allowed in Committed Config | Forbidden in Committed Config |
|---|---|
| Env var names (`env: DEVENV_REGISTRY_TOKEN`) | Literal passwords, tokens, API keys, or `password:` / `private_key:` keys |
| Paths to local files outside the repo (`~/.config/devenv/kubeconfig`) | Base64-encoded credential blobs |
| Public non-secret URLs (`https://registry.example.invalid`) | `.env` files containing real values |
| Public SSH key fingerprints (if already public) | PEM / `PRIVATE KEY` blocks or kubeconfig client keys |

### CLI & Guest Protections

- **No literal secret flags:** CLI commands reject `--token <literal>` flags; pass `--token-env NAME` instead so values never land in shell history or process argv listings.
- **Stage scoping:** Pipeline stages receive only the `secret_refs` they explicitly declare, injected into the child process environment for that stage alone.
- **Ephemeral guest hygiene:** Secrets stay in memory (`cvm --vault`) or use SSH agent forwarding rather than being copied onto guest disks.
- **`.gitignore` defense-in-depth:** The repo's `.gitignore` blocks `config/devenv.local.yaml`, `*.local.yaml`, `hosts.local/`, `.env`, `.env.*` (except `.env.example`), `**/*.pem`, `**/*.key`, `**/id_rsa`, `**/id_ed25519`, `**/kubeconfig`, `**/*kubeconfig*`, `**/credentials.json`, and cloud credential files.

---

## 6. Common Validation & Runtime Errors

| Error Code | Typical Cause | Resolution |
|---|---|---|
| `invalid_input` | Inline secret key (`password`, `token`, PEM) in YAML, invalid host `id` pattern, or empty `preferred_host_types` | Replace inline secrets with `secret_refs`; validate YAML against `contracts/*.schema.json` |
| `authz` | Required secret env var (e.g., `DEVENV_REGISTRY_TOKEN`) is unset during `publish` or remote MCP call is unauthenticated | Export the variable in your shell or configure keychain/vault |
| `missing_tool` | Required CLI binary (`docker`, `kubectl`, `virsh`) or optional signing identity is absent | Install the tool on the target host or run `devenv doctor` to list prerequisites |
| Warning: missing local overlay | `config/devenv.local.yaml` does not exist yet | Create `config/devenv.local.yaml` for live lab operations (not required for fixture-based tests) |
