---
name: lustre-cloudlab-orchestrator
description: Automate Lustre filesystem setup for CloudLab clusters from a local orchestrator directory using CSV-controlled inputs and machine SSH mappings. Use when users need to collect machine layout, validate root SSH access, discover interfaces/disks, optionally create server partitions, generate MGT/MDT/OST mount plans, run Lustre mounts, verify clients with lfs df -h, and optionally run MPICH, Darshan, and Globus setup steps.
---

# Lustre CloudLab Orchestrator

## Overview

Use this skill to run a full CSV-driven Lustre orchestration workflow for CloudLab machines. Remote steps are executed as root via `sudo -i bash -s`.

## Location

Skill root:
- `/Users/user/dirlab/repos/hpc-io-stack-tuning/skills/lustre-cloudlab-orchestrator`

Main runner:
- `scripts/lustre_cloudlab_setup.py`

Skill-local helper scripts (updated versions):
- `scripts/mount_lustre.sh`
- `scripts/mpich_setup.sh`
- `scripts/darshan_setup_clients.sh`
- `scripts/setup_globus_personal.sh`
- `scripts/software_inventory_probe.py` (software/filesystem setup probe)

## Workflow

1. Ask which directory will orchestrate Lustre setup.
2. Initialize the `inputs/`, `outputs/`, and `logs/` directories under that orchestrator directory.
3. Require the user to set the run-root `orchestrator_dir` in `inputs/lustre_inputs.csv`.
4. Require the user to populate machine layout in `inputs/machine_ssh_map.csv`.
5. Run the workflow and review generated reports.
6. Enable destructive and mount steps only after plan review.

Role convention:
- `serverX`: Lustre servers (MGS/MDS/OSS)
- `nodeX`: Lustre clients

Mount lifecycle operations in `run` (set `mount_operation` when `execute_mount=yes`):
- `format_and_mount`: initial setup or full reformat + mount.
- `unmount_remount`: unmount all Lustre mountpoints, then mount existing formatted targets.
- `unmount_reformat_remount`: unmount all, reformat targets, then mount.

Unmount order:
- Clients first (`/mnt/<fs_name>`)
- OST mountpoints next
- MDT mountpoints next
- MGT mountpoint last
- Busy unmount handling: each unmount retries with process cleanup (`fuser` / `lsof` + kill) before final lazy unmount fallback.
- For `unmount_remount` and `unmount_reformat_remount`, target block devices are resolved from current live Lustre mounts before unmounting; if Lustre is already down, run `format_and_mount` first.

Mount order:
- Serial: `mkfs MGS/MGT -> mkfs MDT(s) -> mount MGT -> mount MDT(s)` (mkfs skipped in `unmount_remount`)
- Parallel: `(mkfs OSTx -> mount OSTx)` across OST targets (mkfs skipped in `unmount_remount`)
- Parallel: client mounts across all `nodeX`

## Commands

Initialize templates:

```bash
python3 scripts/lustre_cloudlab_setup.py init \
  --orchestrator-dir /path/to/orchestrator \
  --prefill-machine-map
```

Run workflow:

```bash
python3 scripts/lustre_cloudlab_setup.py run \
  --orchestrator-dir /path/to/orchestrator
```

Read-only preflight (configuration remains unchanged):

```bash
python3 scripts/lustre_cloudlab_setup.py run \
  --orchestrator-dir /path/to/orchestrator \
  --preflight-only
```

## CSV Inputs

- `inputs/lustre_inputs.csv`: single source of user settings
- `inputs/machine_ssh_map.csv`: `id,ssh_command,machine_type`
- `outputs/`: generated plans, validation reports, and inventories
- `logs/`: timestamped orchestration and probe logs

See [references/csv_schemas.md](references/csv_schemas.md) for schema details and generated artifact explanations.
See [references/software_stack_knowledge.md](references/software_stack_knowledge.md) for validated software layout/setup knowledge and drift notes.

## Optional Post-Setup

The workflow can call these skill-local scripts:
- `scripts/mpich_setup.sh`
- `scripts/darshan_setup_clients.sh`
- `scripts/setup_globus_personal.sh` (streamed to `node0` and run there as remote root)

Enable via `lustre_inputs.csv`:
- `optional_run_mpich_setup=yes`
- `optional_run_darshan_setup=yes`
- `optional_run_globus_setup=yes`
- `optional_generate_software_inventory=yes`
- `allow_degraded_ost_mounts=yes` to continue with healthy OSTs when a subset of OST servers is down

When `optional_run_globus_setup=yes`:
- `filesystem_name` is passed automatically to `setup_globus_personal.sh`.
- owner username is inferred automatically from `machine_ssh_map.csv` SSH commands (prefers `node0` user).
- the helper is streamed to `node0` over SSH and executed via `sudo -i bash -s`.

Software inventory probe (standalone):

```bash
python3 scripts/software_inventory_probe.py \
  --orchestrator-dir /path/to/orchestrator \
  --machine-id node0
```
