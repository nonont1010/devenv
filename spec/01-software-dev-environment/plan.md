# Implementation Plan: Software Development Environment (devenv)

## 1. Goal

Deliver a **facade control plane** that inventories abstract **host types** (mapped locally to concrete machines), runs build→test→deploy→manage over a declared target matrix (local filesystem, Docker, Linux/Windows/macOS/FreeBSD/OpenBSD VMs, Kubernetes), schedules work by **capacity class** (with AWS/Azure/GCP SKU equivalents), injects **secrets only from the environment**, and accepts **new orchestrators and guest OSes** via plugin contracts — reusing `cvm`, `iacforge`, `lin-devvm`, `win-devvm`, `gha-vm-runners`, `build-tooling`, `mgtls`, and GMAC.

Public git content must never contain personal hostnames, IPs, or secret values. Concrete lab binding lives in **gitignored** `config/devenv.local.yaml`.

## 2. Motivation (Measured)

- **~170+** repos under operator accounts with disconnected infra CLIs.
- A single Linux vm_farm host already runs **12** libvirt domains via sibling scripts; no unified entrypoint.
- Committed catalogs previously named personal machines — unsuitable for a **public** GitHub repo.
- GHA workflows for key repos are **disabled**; `local-ci.sh` is the real gate without capacity-aware scheduling.
- Required ship surface spans **8+** runtime kinds plus cloud size mapping for future burst.

## 3. Architecture Changes

```
Current:
  human/agent → {build-tooling | cvm | lin-devvm | win-devvm | gha | iacforge | …}

Proposed:
  human / agent / CI
       │  env: GITHUB_TOKEN, DEVENV_*, …   (never from git)
       ▼
  ┌──────────────────────────────────────────────────────────┐
  │ devenv core: config merge → dispatch → capacity place    │
  │ surfaces: CLI | MCP | docs/portal plugin                 │
  └───────────┬──────────────┬──────────────┬────────────────┘
              ▼              ▼              ▼
        HostType +      Orchestrator   GuestOS + Pipeline
        local inventory  Driver        capacity scheduler
              │              │              │
              ▼              ▼              ▼
   apple_silicon_workstation / linux_x86_vm_farm /
   linux_rolling_workstation / proxmox_control_plane
   (concrete SSH/paths only from devenv.local.yaml)
```

See `docs/architecture/` (system) and `docs/user/` (operator) after Task 0 docs land. ASCII overview: `diagrams/topology.txt`.

## 4. Contracts & Schemas

| Seam | Contract |
|---|---|
| JSON I/O | `envelope.schema.json` |
| Hosts | `host.schema.json` (`host_type` required) |
| Targets | `target.schema.json` (`preferred_host_types`) |
| Capacity | `capacity.schema.json` + `capacity.md` |
| Secrets | `secrets.md` |
| Artifacts / Pipelines | `artifact.schema.json`, `pipeline.schema.json` |
| Drivers | `orchestrator.md`, `guest-os.md` |
| Surfaces | `surfaces.md` |

### Config files

| File | Committed? | Contents |
|---|---|---|
| `config/devenv.yaml` | **yes** | host_types, targets, capacity, task_profiles, secret_refs (**names only**) |
| `config/devenv.local.yaml` | **no** (gitignored) | concrete hosts, SSH, tooling paths |
| `.env` / kubeconfigs / `*.pem` | **no** | never |

Merge: `devenv.yaml` ← overlay `devenv.local.yaml`. Missing local file → doctor warns; unit tests use fixtures under `tests/fixtures/`.

### Seed targets (preferred_host_types)

| Target id | Orchestrator | Preferred host_type(s) |
|---|---|---|
| `local.fs` | `local_fs` | any workstation / farm |
| `linux.amd64.docker` | `docker` | `linux_x86_vm_farm` |
| `linux.arm64.docker` | `docker` | `apple_silicon_workstation` |
| `linux.amd64.vm.*` | `libvirt` | `linux_x86_vm_farm` |
| `windows.amd64.vm` | `libvirt` | `linux_x86_vm_farm` |
| `windows.arm64.vm` | `parallels` | `apple_silicon_workstation` |
| `darwin.arm64.*` | `local_fs` / `tart` | `apple_silicon_workstation` |
| `freebsd.*.vm` / `openbsd.*.vm` | `qemu_bsd` | arch-matching workstation/farm |
| `k8s.default` | `kubernetes` | `proxmox_control_plane` |

### Capacity → task (summary)

`lint_smoke→nano`, `unit_fast→micro`, `integration→small`, `system_e2e→medium`, `compile_rust_large→large`, `compile_release_matrix→xlarge`, `ml_gpu→gpu_*`. Cloud SKU examples in `config/devenv.yaml` and `contracts/capacity.md`.

## 5. Global Constraints

1. **Secrets never in git.** Only env var names / path_env in config. Validation rejects inline `password`/`token`/`private_key` keys. See `contracts/secrets.md`.
2. **No personal hostnames in committed YAML/docs** intended for GitHub. Use host_types; local inventory is gitignored.
3. **No reimplementation** of Stable `cvm` / `*-devvm` backends.
4. **No new mandatory cloud dependencies**; cloud SKUs are capacity *equivalents*.
5. **Idempotent deploy/destroy.**
6. **Secrets never on guest disks** by default (`cvm --vault` / agent / mgtls).
7. **Self-hosted runners: private repos only.**
8. **Uniform surfaces** CLI + MCP for v1 commands.
9. **verify.sh** one-line PASS/FAIL; skipped ≠ passed.
10. Extending OS/orchestrator = plugin + tests; no core fork.
11. Capacity scheduler must prefer smallest sufficient class (don't reserve `xlarge` for `lint_smoke`).

## 6. Pre-Build Exhaustive Test Matrix

| ID | Dimension | Scenario | Expected | Tier | File |
|---|---|---|---|---|---|
| TC-01 | Happy | `hosts list` with fixture local inventory (4 host_types) | Envelope ok; types present | smoke | `tests/smoke/test_cli_hosts.py` |
| TC-02 | Happy | `targets list` from `config/devenv.yaml` | All seed target ids | smoke | `tests/smoke/test_cli_targets.py` |
| TC-03 | Happy | `local_fs.deploy` tiny dir | Handle + digest | unit | `tests/unit/test_orch_local_fs.py` |
| TC-04 | Happy | `docker.deploy` dry-run | Plan ok without daemon if dry_run | integration | `tests/integration/test_orch_docker.py` |
| TC-05 | Happy | linux guest argv via fake Runner | Matches lin-devvm contract | unit | `tests/unit/test_guest_linux.py` |
| TC-06 | Happy | Pipeline verify_script | Stage ok iff verify PASS | integration | `tests/integration/test_pipeline.py` |
| TC-07 | Boundary | Host id invalid | `invalid_input` | unit | `tests/unit/test_host_schema.py` |
| TC-08 | Boundary | Target empty preferred_host_types | Validation error | unit | `tests/unit/test_target_schema.py` |
| TC-09 | Boundary | capacity place lint_smoke | Selects `nano`, not xlarge | unit | `tests/unit/test_capacity.py` |
| TC-10 | Negative | Unknown orchestrator | `unknown_orchestrator` | unit | `tests/unit/test_registry.py` |
| TC-11 | Negative | Deploy needing parallels on farm host | `unsupported_platform` | unit | `tests/unit/test_doctor.py` |
| TC-12 | Adversarial | Path traversal in local_fs | Rejected | security | `tests/security/test_path_confine.py` |
| TC-13 | Adversarial | MCP unauth remote | `authz` | security | `tests/security/test_mcp_authz.py` |
| TC-14 | Idempotency | Double deploy same digest | Same handle | integration | `tests/integration/test_deploy_idempotent.py` |
| TC-15 | Idempotency | Double destroy | No-op ok | unit | `tests/unit/test_destroy_idempotent.py` |
| TC-16 | Concurrency | Parallel deploys | No cross-talk | stress | `tests/stress/test_parallel_deploy.py` |
| TC-17 | Fault | Docker down fake | `dependency_fault` | torture | `tests/torture/test_docker_down.py` |
| TC-18 | Fault | Guest SSH refuse | Typed fault | torture | `tests/torture/test_guest_ssh_fail.py` |
| TC-19 | Partial | Kill mid-copy | Repair or `partial_state` | torture | `tests/torture/test_partial_copy.py` |
| TC-20 | Contract | All OrchestratorDrivers | Shared suite green | contract | `tests/contract/test_orchestrator_contract.py` |
| TC-21 | Contract | All GuestOSDrivers | Fake runner | contract | `tests/contract/test_guest_contract.py` |
| TC-22 | Surface | CLI vs MCP hosts list | Identical data | contract | `tests/contract/test_surface_parity.py` |
| TC-23 | System | Reference build matrix (opt-in) | Digests recorded | system | `tests/system/test_ref_matrix.py` |
| TC-24 | System | BSD guest (opt-in host) | Ready handle | system | `tests/system/test_bsd_guest.py` |
| TC-25 | System | k8s dry-run | ok or counted skip | system | `tests/system/test_k8s_dry_run.py` |
| TC-26 | Perf | Local probe budget | p95 &lt; 5s | perf | `tests/perf/test_probe_budget.py` |
| TC-27 | Ops | Envelope on failure | Schema valid | unit | `tests/unit/test_envelope.py` |
| TC-28 | Regression | Driver without EXAMPLES | Contract fail | contract | `tests/contract/test_orchestrator_contract.py` |
| TC-SEC-01 | Security | No secrets in tracked tree | Scanner clean | security | `tests/security/test_no_secrets_in_repo.py` |
| TC-SEC-02 | Security | Inline password in config | Validation error | unit | `tests/unit/test_config_secrets.py` |
| TC-SEC-03 | Security | Missing token env on publish | `authz`/`missing_tool` | unit | `tests/unit/test_config_secrets.py` |
| TC-CAP-01 | Happy | Map compile_rust_large → large + aws examples | non-empty SKU list | unit | `tests/unit/test_capacity.py` |
| TC-CAP-02 | Boundary | Place when farm free RAM &lt; large | Falls back or typed fault | unit | `tests/unit/test_capacity.py` |

## 7. Tasks

### Task 0: Architecture + user documentation & diagrams
**Files:** `docs/architecture/**`, `docs/user/**`, `spec/.../diagrams/*`  
**Produces:** System context, component, sequence (build/test/deploy), capacity placement, secrets injection diagrams + user guide  
- [ ] Write docs with mermaid + ASCII; no personal hostnames  
- [ ] Link from README  
- [ ] Verify: links resolve; `rg` for forbidden hostnames in `docs/` and `config/devenv.yaml` returns none of lab-specific DNS names

### Task 1: Bootstrap repo skeleton + verify gate
**Files:** `pyproject.toml`, `src/devenv/**`, `scripts/verify.sh`, `tests/smoke/**`, `AGENTS.md`, `.env.example`  
**Produces:** Installable package; verify.sh --quick  
- [ ] Smoke stubs; verify template  
- [ ] Verify: `scripts/verify.sh --quick`

### Task 2: Schemas + envelope + config merge
**Files:** `src/devenv/core/{schema,config,envelope}.py`, unit tests for schema/secrets  
**Produces:** Validators; merge devenv.yaml + local; reject secret literals  
- [ ] TC-07,08,27,SEC-02  
- [ ] Verify: `scripts/verify.sh --only schema,config`

### Task 3: Host registry + doctor (host_types + local inventory)
**Files:** `src/devenv/core/hosts.py`, fixtures (not real DNS names in committed hosts/), tests  
**Produces:** `devenv hosts list|probe|doctor`  
- [ ] TC-01,11 — fixtures under `tests/fixtures/lab.local.yaml`  
- [ ] Verify: `scripts/verify.sh --tier smoke,unit`

### Task 4: Target registry + capacity scheduler
**Files:** `src/devenv/core/{targets,capacity}.py`, tests  
**Produces:** targets from committed config; `place(task_profile)`  
- [ ] TC-02,09,CAP-01,CAP-02  
- [ ] Verify: `scripts/verify.sh --quick`

### Task 5: Orchestrator plugin registry + local_fs + docker
**Files:** `src/devenv/orchestrators/**`, contract/security tests  
**Produces:** First drivers + TC-03,04,10,12,14,15,17,20,28  
- [ ] Verify: `scripts/verify.sh --tier smoke,unit,integration,contract,security`

### Task 6–14
Unchanged intent from prior plan (guests, remaining orchestrators, CLI/MCP, pipelines, registry, trust, system matrix, bootstrap checklist, as-built) — with host_type language and secret injection throughout. See `tasks.md`.

## 8. Threat & Failure Model

| Threat | Mitigation |
|---|---|
| Secrets committed | `.gitignore`, SEC tests, config validator, pre-commit scan |
| Hostname leakage in public docs | host_types only; review checklist |
| Untrusted PR on self-hosted runner | private repos only; prefer local-ci |
| Path traversal | TC-12 workdir jail |
| Over-provision capacity | smallest-fit scheduler; TC-09 |
| Missing env token | typed `authz`/`missing_tool`; no prompt-to-disk |
| Guest disk secret residue | vault / no default key copy |

## 9. Verification Plan

```bash
scripts/verify.sh --quick
scripts/verify.sh --tier smoke,unit,integration,contract,security
# Opt-in live:
scripts/verify.sh --tier system   # requires devenv.local.yaml + tools
```

## 10. Parallel execution map (this milestone)

| Stream | Model tier | Owns |
|---|---|---|
| Docs/diagrams | high-quality doc model | Task 0 |
| Scaffold + verify.sh | fast/cheap | Task 1 |
| Config/schema/capacity/secrets | strong coding | Tasks 2–4 |
| Orchestrators local_fs+docker | strong coding TDD | Task 5 |

Integrator merges and runs `scripts/verify.sh`.
