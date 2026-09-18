# Retained c6620 logs

Only logs that document the final successful setup are retained here.

## Full cluster setup

- `lustre_setup_20260917_150258.log`
  - All 27 machines passed SSH/root validation.
  - MGT, MDT0, and OST0-OST31 completed successfully.
  - All 10 clients mounted and verified the filesystem.
  - MPICH completed for 10 clients.
  - Darshan 3.5.0 completed with zero failed clients.
  - Globus Connect Personal 3.3.1 installed successfully on node0.
  - The workflow ended with `Workflow complete.`

## Software inventory

- `software_probe_node0_20260917_151017.log`
  - Raw command evidence for the final node0 software and filesystem inventory.
  - Corresponding structured reports are in `../outputs/software_inventory_node0.{md,csv}`.

Older failed, incomplete, preflight-only, and superseded successful runs were removed. Their tracked versions remain recoverable from Git history.
