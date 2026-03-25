# CSV Schemas

## 1) `lustre_inputs.csv`

Use this as the single control surface for user choices. Keep one row per setting.

Columns:
- `input_key`: Stable setting key read by the orchestrator.
- `what_is_user_inputting`: Plain-language explanation of what to decide.
- `sample_value_range_or_example`: Example syntax or valid range.
- `default_value`: Used only when `actual_input` is empty.
- `actual_input`: User-provided value.

Important inputs:
- `orchestrator_dir`: Required. Must be the absolute path where CSV inputs, generated reports, and logs are stored.
- `mount_operation`: Controls the lifecycle action executed when `execute_mount=yes`.
  - `format_and_mount`: Format targets and mount (initial provisioning behavior).
  - `unmount_remount`: Unmount in reverse dependency order, then mount without reformatting.
  - `unmount_reformat_remount`: Unmount in reverse dependency order, reformat targets, then remount.
  - Unmount order is `clients -> OST -> MDT -> MGT`; each unmount retries and, if busy, the script kills active users on that mount before retrying.
  - Remount modes resolve the exact block devices from currently mounted Lustre targets before unmount; if Lustre is not mounted, use `format_and_mount` first.
- `optional_generate_software_inventory`: If `yes`, run machine-level software probe and write inventory artifacts.
- `software_inventory_machine_id`: Machine ID to probe (for example `node0`); must exist in `machine_ssh_map.csv`.
- `optional_run_globus_setup`: If `yes`, run local `setup_globus_personal.sh` helper. This step must be executed by a local root user.
  - Filesystem argument is taken from `filesystem_name`.
  - Owner username is inferred from `machine_ssh_map.csv` SSH commands (prefers `node0` user when present).
- `partition_targets_json`: Defines how many Lustre-target partitions should be available per server disk.
  - `AUTO_EXISTING_PARTITIONED_DISKS`: Auto-select one target only on disks that already contain partitions.
  - `AUTO_ONE_PER_DISK`: Auto-select one target per discovered disk (including currently unpartitioned disks; may require partitioning first).
  - JSON object mode: Explicit per-server/per-disk counts. Example: `{"server0":{"/dev/nvme0n1":1,"/dev/nvme1n1":1},"server1":{"/dev/sdb":2}}`.
- `run_partitioning`: Controls whether the script performs destructive partition creation on server disks.
  - `no`: Discovery/planning only. No partition table changes.
  - `yes`: Apply partition logic remotely, optionally reboot, then validate.
- `allow_degraded_ost_mounts`: If `yes`, continue after partial OST mount failures as long as at least one OST succeeds. This preserves the planned OST indices but leaves failed OSTs offline until they are repaired and mounted later.

## 2) `machine_ssh_map.csv`

Machine layout and SSH mapping.

Columns:
- `id`: Node role identifier (for example `server0`, `server1`, `node0`).
- `ssh_command`: Full SSH command, for example `ssh user@host.utah.cloudlab.us`.
- `machine_type`: `server` or `client`.

Rules:
- IDs must be unique.
- Every `ssh_command` must start with `ssh`.
- `server*` rows are eligible for MGT/MDT/OST assignment.
- `node*` rows are treated as clients.

## Generated Artifacts in Orchestrator Directory

- `ssh_validation_report.csv`: Per-node SSH/root access check results before any provisioning steps.
- `interface_inventory.csv`: Per-node 10.10.1.x interface detection used for `lnet networks=tcp(<iface>)` configuration.
- `disk_inventory.csv`: Per-server disk list and current partition counts from `lsblk`.
- `partition_plan_resolved.csv`: Final interpreted partition request after expanding `partition_targets_json` into explicit server+disk counts.
- `partition_validation.csv`: Validation report showing discovered partitions and which partitions were selected as Lustre candidates.
- `lustre_mount_plan.csv`: Final role-to-device map (MGT/MDT/OST index, machine, block device, mountpoint) that would be used for mkfs/mount.
- `client_lfs_df_report.txt`: Client-side `lfs df -h` output after mount verification, if mount+verify is enabled.
- `software_inventory_<machine_id>.md`: Human-readable validated software layout, binaries, env vars, and setup script inventory.
- `software_inventory_<machine_id>.csv`: Structured version of the software inventory for automation/diffing.
- `lustre_setup_logs/software_probe_<machine_id>_<timestamp>.log`: Raw probe command log from the inventory scan.
- `lustre_setup_logs/lustre_setup_*.log`: Timestamped detailed execution log with every local/remote command outcome.
