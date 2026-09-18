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
- `optional_run_globus_setup`: If `yes`, stream `setup_globus_personal.sh` to `node0` and execute it as remote root.
  - Filesystem argument is taken from `filesystem_name`.
  - Owner username is inferred from `machine_ssh_map.csv` SSH commands (prefers `node0` user when present).
- `partition_targets_json`: Defines how many Lustre-target partitions should be available per server disk.
  - `AUTO_EXISTING_PARTITIONED_DISKS`: Auto-select one target only on disks that already contain partitions.
  - `AUTO_ONE_PER_DISK`: Ensure one target per discovered disk. Existing viable unmounted partitions are preserved and reused; a target is created only on a completely blank disk when `run_partitioning=yes`. Non-empty disks without a viable target are rejected instead of being automatically repartitioned.
  - JSON object mode: Explicit per-server/per-disk counts. Example: `{"server0":{"/dev/nvme0n1":1,"/dev/nvme1n1":1},"server1":{"/dev/sdb":2}}`.
- `run_partitioning`: Controls whether the script performs destructive partition creation on server disks.
  - `no`: Discovery/planning only. No partition table changes.
  - `yes`: Apply partition logic remotely, optionally reboot, then validate.
- `allow_degraded_ost_mounts`: If `yes`, continue after partial OST mount failures as long as at least one OST succeeds. This preserves the planned OST indices but leaves failed OSTs offline until they are repaired and mounted later.
- `server_ssh_gateway_id`: Optional client machine ID used as a stable SSH execution gateway for all `serverX` hosts over their private names. Use a client such as `node0`, because clients are not partitioned or rebooted during server provisioning.
- `max_parallel_server_jobs`: Caps concurrent server operations between 1 and 32. Use 8 or fewer when all server SSH sessions are routed through one gateway to avoid SSH `MaxStartups` connection drops.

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

## Generated Artifacts

- `outputs/ssh_validation_report.csv`: Per-node SSH/root access check results before any provisioning steps.
- `outputs/interface_inventory.csv`: Per-node 10.10.1.x interface detection used for `lnet networks=tcp(<iface>)` configuration.
- `outputs/disk_inventory.csv`: Per-server disk list and current partition counts from `lsblk`.
- `outputs/partition_plan_resolved.csv`: Final interpreted partition request after expanding `partition_targets_json` into explicit server+disk counts.
- `outputs/partition_validation.csv`: Validation report showing discovered partitions and which partitions were selected as Lustre candidates.
- `outputs/lustre_mount_plan.csv`: Final role-to-device map (MGT/MDT/OST index, machine, block device, mountpoint) that would be used for mkfs/mount.
- `outputs/client_lfs_df_report.txt`: Client-side `lfs df -h` output after mount verification, if mount+verify is enabled.
- `outputs/software_inventory_<machine_id>.md`: Human-readable validated software layout, binaries, env vars, and setup script inventory.
- `outputs/software_inventory_<machine_id>.csv`: Structured version of the software inventory for automation/diffing.
- `logs/software_probe_<machine_id>_<timestamp>.log`: Raw probe command log from the inventory scan.
- `logs/lustre_setup_*.log`: Timestamped detailed execution log with every local/remote command outcome.
