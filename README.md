# cloudlab-lustre-skills

Central repository for the CloudLab Lustre orchestration skill and its generated run artifacts.

## Repository Layout

- `skill/lustre-cloudlab-orchestrator/`
  - The skill implementation (`SKILL.md`, agents metadata, scripts, references).
  - Includes lifecycle mount modes (`format_and_mount`, `unmount_remount`, `unmount_reformat_remount`) and software inventory probe support.

- `runs/c6620/inputs/`
  - Input control files used by the orchestrator (`lustre_inputs.csv`, `machine_ssh_map.csv`).

- `runs/c6620/outputs/`
  - Generated CSV/TXT/MD outputs from orchestration and software inventory probing.

- `runs/c6620/logs/`
  - Detailed execution logs (`lustre_setup_*.log`, `software_probe_*.log`).

## Included Artifacts

This snapshot includes:

- Lustre orchestration outputs (validation reports, partition and mount plans, client `lfs df` report).
- Software inventory outputs from live probe of `node0`:
  - `software_inventory_node0.md`
  - `software_inventory_node0.csv`

## Usage

From this repository root:

```bash
python3 skill/lustre-cloudlab-orchestrator/scripts/lustre_cloudlab_setup.py run \
  --orchestrator-dir runs/c6620
```

Read-only preflight:

```bash
python3 skill/lustre-cloudlab-orchestrator/scripts/lustre_cloudlab_setup.py run \
  --orchestrator-dir runs/c6620 \
  --preflight-only
```

Software inventory probe only:

```bash
python3 skill/lustre-cloudlab-orchestrator/scripts/software_inventory_probe.py \
  --orchestrator-dir runs/c6620 \
  --machine-id node0
```

## Notes

- Remote operations are executed as root via `sudo -i`.
- Outputs in `runs/c6620` are environment-specific snapshots and can change across cluster rebuilds/reformats.
