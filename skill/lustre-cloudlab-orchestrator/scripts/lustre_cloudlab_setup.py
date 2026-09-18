#!/usr/bin/env python3
"""CSV-driven Lustre setup orchestrator for CloudLab clusters."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import logging
import os
import re
import shlex
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

INPUT_COLUMNS = [
    "input_key",
    "what_is_user_inputting",
    "sample_value_range_or_example",
    "default_value",
    "actual_input",
]

INPUT_SCHEMA_ROWS = [
    {
        "input_key": "orchestrator_dir",
        "what_is_user_inputting": "Required absolute path where inputs, outputs, and logs are stored",
        "sample_value_range_or_example": "/path/to/orchestrator",
        "default_value": "",
        "actual_input": "",
    },
    {
        "input_key": "filesystem_name",
        "what_is_user_inputting": "Lustre filesystem name",
        "sample_value_range_or_example": "hasanfs",
        "default_value": "hasanfs",
        "actual_input": "",
    },
    {
        "input_key": "mgt_server_id",
        "what_is_user_inputting": "Server ID for MGS/MGT",
        "sample_value_range_or_example": "server0",
        "default_value": "server0",
        "actual_input": "",
    },
    {
        "input_key": "mdt_count",
        "what_is_user_inputting": "How many MDTs to create",
        "sample_value_range_or_example": "1..N",
        "default_value": "1",
        "actual_input": "",
    },
    {
        "input_key": "ost_count",
        "what_is_user_inputting": "How many OSTs to create",
        "sample_value_range_or_example": "1..N",
        "default_value": "1",
        "actual_input": "",
    },
    {
        "input_key": "mgs_nid_ip",
        "what_is_user_inputting": "MGS NID IP (10.10.1.x). AUTO uses mgt_server_id 10.10.1.x",
        "sample_value_range_or_example": "AUTO or 10.10.1.1",
        "default_value": "AUTO",
        "actual_input": "",
    },
    {
        "input_key": "partition_targets_json",
        "what_is_user_inputting": "How many Lustre-target partitions are needed per server disk (AUTO modes or explicit JSON map)",
        "sample_value_range_or_example": 'AUTO_EXISTING_PARTITIONED_DISKS | AUTO_ONE_PER_DISK | {"server0":{"/dev/nvme0n1":1,"/dev/nvme1n1":1}}',
        "default_value": "AUTO_EXISTING_PARTITIONED_DISKS",
        "actual_input": "",
    },
    {
        "input_key": "run_partitioning",
        "what_is_user_inputting": "If yes, perform destructive remote partition creation/reconfiguration on server disks",
        "sample_value_range_or_example": "yes/no",
        "default_value": "no",
        "actual_input": "",
    },
    {
        "input_key": "reboot_after_partitioning",
        "what_is_user_inputting": "Reboot servers after partitioning",
        "sample_value_range_or_example": "yes/no",
        "default_value": "yes",
        "actual_input": "",
    },
    {
        "input_key": "reboot_wait_seconds",
        "what_is_user_inputting": "Wait time after reboot before validation",
        "sample_value_range_or_example": "60..240",
        "default_value": "120",
        "actual_input": "",
    },
    {
        "input_key": "execute_mount",
        "what_is_user_inputting": "Execute mkfs/mount on servers and mount on clients",
        "sample_value_range_or_example": "yes/no",
        "default_value": "no",
        "actual_input": "",
    },
    {
        "input_key": "mount_operation",
        "what_is_user_inputting": "Mount lifecycle action to execute when execute_mount=yes",
        "sample_value_range_or_example": "format_and_mount | unmount_remount | unmount_reformat_remount",
        "default_value": "format_and_mount",
        "actual_input": "",
    },
    {
        "input_key": "verify_client_lfs_df",
        "what_is_user_inputting": "Run 'lfs df -h' on each client after mount",
        "sample_value_range_or_example": "yes/no",
        "default_value": "yes",
        "actual_input": "",
    },
    {
        "input_key": "allow_degraded_ost_mounts",
        "what_is_user_inputting": "If yes, continue setup when some OST mount jobs fail and keep successful OSTs online",
        "sample_value_range_or_example": "yes/no",
        "default_value": "no",
        "actual_input": "",
    },
    {
        "input_key": "ssh_timeout_seconds",
        "what_is_user_inputting": "SSH connect/command timeout",
        "sample_value_range_or_example": "5..60",
        "default_value": "20",
        "actual_input": "",
    },
    {
        "input_key": "strict_host_key_checking",
        "what_is_user_inputting": "Use strict host key checking for SSH",
        "sample_value_range_or_example": "yes/no",
        "default_value": "no",
        "actual_input": "",
    },
    {
        "input_key": "server_ssh_gateway_id",
        "what_is_user_inputting": "Optional reachable machine used to execute SSH to serverX over the private network",
        "sample_value_range_or_example": "node0 or empty for direct server SSH",
        "default_value": "",
        "actual_input": "",
    },
    {
        "input_key": "max_parallel_server_jobs",
        "what_is_user_inputting": "Maximum concurrent server jobs; keep at or below 8 when using one SSH gateway",
        "sample_value_range_or_example": "1..32",
        "default_value": "8",
        "actual_input": "",
    },
    {
        "input_key": "optional_run_mpich_setup",
        "what_is_user_inputting": "Run optional MPICH post-setup script",
        "sample_value_range_or_example": "yes/no",
        "default_value": "no",
        "actual_input": "",
    },
    {
        "input_key": "optional_run_darshan_setup",
        "what_is_user_inputting": "Run optional Darshan post-setup script",
        "sample_value_range_or_example": "yes/no",
        "default_value": "no",
        "actual_input": "",
    },
    {
        "input_key": "optional_run_globus_setup",
        "what_is_user_inputting": "Run optional Globus Connect Personal setup on node0 as remote root",
        "sample_value_range_or_example": "yes/no",
        "default_value": "no",
        "actual_input": "",
    },
    {
        "input_key": "darshan_version",
        "what_is_user_inputting": "Darshan version for optional setup",
        "sample_value_range_or_example": "3.5.0",
        "default_value": "3.5.0",
        "actual_input": "",
    },
    {
        "input_key": "optional_generate_software_inventory",
        "what_is_user_inputting": "Run optional software inventory probe on one machine and write report artifacts",
        "sample_value_range_or_example": "yes/no",
        "default_value": "no",
        "actual_input": "",
    },
    {
        "input_key": "software_inventory_machine_id",
        "what_is_user_inputting": "Machine ID used for software inventory probe",
        "sample_value_range_or_example": "node0",
        "default_value": "node0",
        "actual_input": "",
    },
]

MACHINE_COLUMNS = ["id", "ssh_command", "machine_type"]

MACHINE_EXAMPLE_ROWS = [
    ("server0", "ssh user@server0.utah.cloudlab.us", "server"),
    ("server1", "ssh user@server1.utah.cloudlab.us", "server"),
    ("node0", "ssh user@node0.utah.cloudlab.us", "client"),
    ("node1", "ssh user@node1.utah.cloudlab.us", "client"),
]


@dataclass
class Machine:
    machine_id: str
    ssh_command: str
    machine_type: str


@dataclass
class CmdResult:
    returncode: int
    stdout: str
    stderr: str
    cmd_display: str


@dataclass(frozen=True)
class OrchestratorPaths:
    root: Path
    inputs: Path
    outputs: Path
    logs: Path

    @classmethod
    def from_root(cls, root: Path) -> "OrchestratorPaths":
        return cls(
            root=root,
            inputs=root / "inputs",
            outputs=root / "outputs",
            logs=root / "logs",
        )


class WorkflowError(RuntimeError):
    pass


def to_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    return default


def to_int(value: str, field_name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise WorkflowError(f"Invalid integer for {field_name}: {value}") from exc


def write_csv(path: Path, columns: List[str], rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def init_templates(orchestrator_dir: Path, prefill_machine_map: bool, force: bool) -> None:
    paths = OrchestratorPaths.from_root(orchestrator_dir)
    inputs_path = paths.inputs / "lustre_inputs.csv"
    map_path = paths.inputs / "machine_ssh_map.csv"

    if inputs_path.exists() and not force:
        raise WorkflowError(f"Refusing to overwrite existing file: {inputs_path}")
    if map_path.exists() and not force:
        raise WorkflowError(f"Refusing to overwrite existing file: {map_path}")

    input_rows = []
    for row in INPUT_SCHEMA_ROWS:
        input_rows.append(dict(row))

    write_csv(inputs_path, INPUT_COLUMNS, input_rows)

    machine_rows: List[Dict[str, str]] = []
    if prefill_machine_map:
        for machine_id, ssh_command, machine_type in MACHINE_EXAMPLE_ROWS:
            machine_rows.append(
                {
                    "id": machine_id,
                    "ssh_command": ssh_command,
                    "machine_type": machine_type,
                }
            )

    write_csv(map_path, MACHINE_COLUMNS, machine_rows)

    paths.outputs.mkdir(parents=True, exist_ok=True)
    paths.logs.mkdir(parents=True, exist_ok=True)


def load_inputs(inputs_path: Path) -> Dict[str, str]:
    if not inputs_path.exists():
        raise WorkflowError(f"Input CSV not found: {inputs_path}")

    values: Dict[str, str] = {}
    with inputs_path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = set(INPUT_COLUMNS)
        if set(reader.fieldnames or []) != required:
            raise WorkflowError(
                f"Invalid lustre_inputs.csv header. Expected {INPUT_COLUMNS}, got {reader.fieldnames}"
            )

        for row in reader:
            key = (row.get("input_key") or "").strip()
            if not key:
                continue
            default_val = (row.get("default_value") or "").strip()
            actual_val = (row.get("actual_input") or "").strip()
            values[key] = actual_val if actual_val else default_val

    for required_key in {
        "orchestrator_dir",
        "filesystem_name",
        "mgt_server_id",
        "mdt_count",
        "ost_count",
        "run_partitioning",
        "execute_mount",
        "ssh_timeout_seconds",
    }:
        if required_key not in values:
            raise WorkflowError(f"Missing required input key in lustre_inputs.csv: {required_key}")
    return values


def load_machine_map(map_path: Path) -> List[Machine]:
    if not map_path.exists():
        raise WorkflowError(f"Machine map CSV not found: {map_path}")

    machines: List[Machine] = []
    seen = set()
    with map_path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != MACHINE_COLUMNS:
            raise WorkflowError(
                f"Invalid machine_ssh_map.csv header. Expected {MACHINE_COLUMNS}, got {reader.fieldnames}"
            )
        for row in reader:
            machine_id = (row.get("id") or "").strip()
            ssh_command = (row.get("ssh_command") or "").strip()
            machine_type = (row.get("machine_type") or "").strip().lower()
            if not machine_id:
                continue
            if machine_type not in {"server", "client"}:
                raise WorkflowError(f"Invalid machine_type for {machine_id}: {machine_type}")
            if machine_id in seen:
                raise WorkflowError(f"Duplicate machine id in machine map: {machine_id}")
            seen.add(machine_id)
            if not ssh_command.startswith("ssh "):
                raise WorkflowError(
                    f"ssh_command for {machine_id} must start with 'ssh '. Got: {ssh_command}"
                )
            machines.append(Machine(machine_id, ssh_command, machine_type))

    if not machines:
        raise WorkflowError(f"Machine map has no rows: {map_path}")
    return machines


def setup_logger(log_dir: Path) -> Tuple[logging.Logger, Path]:
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = log_dir / f"lustre_setup_{ts}.log"

    logger = logging.getLogger(f"lustre_setup_{ts}")
    logger.setLevel(logging.DEBUG)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler.setFormatter(file_fmt)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(logging.INFO)
    stream_fmt = logging.Formatter("%(message)s")
    stream_handler.setFormatter(stream_fmt)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)

    return logger, log_path


def run_cmd(
    cmd: List[str],
    timeout: int,
    logger: logging.Logger,
    input_text: str | None = None,
) -> CmdResult:
    cmd_display = shlex.join(cmd)
    logger.debug("RUN local: %s", cmd_display)
    try:
        completed = subprocess.run(
            cmd,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkflowError(f"Command timed out after {timeout}s: {cmd_display}") from exc

    stdout = completed.stdout.strip()
    stderr = completed.stderr.strip()
    if stdout:
        logger.debug("STDOUT (%s):\n%s", cmd_display, stdout)
    if stderr:
        logger.debug("STDERR (%s):\n%s", cmd_display, stderr)

    return CmdResult(completed.returncode, stdout, stderr, cmd_display)


def normalize_ssh_parts(
    ssh_command: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
) -> List[str]:
    parts = shlex.split(ssh_command)
    if not parts or parts[0] != "ssh":
        raise WorkflowError(f"Invalid ssh command: {ssh_command}")

    extra = ["-o", f"ConnectTimeout={timeout_seconds}", "-o", "BatchMode=yes"]
    if not strict_host_key_checking:
        extra.extend(["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null"])

    return ["ssh", *extra, *parts[1:]]


def run_remote_as_root(
    machine: Machine,
    remote_cmd: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> CmdResult:
    payload = f"set -euo pipefail\n{remote_cmd}\n"
    ssh_parts = normalize_ssh_parts(machine.ssh_command, timeout_seconds, strict_host_key_checking)
    cmd = [*ssh_parts, "sudo", "-i", "bash", "-s"]
    return run_cmd(cmd, timeout_seconds, logger, input_text=payload)


def run_local_script_remote_as_root(
    machine: Machine,
    script_path: Path,
    script_args: List[str],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> CmdResult:
    if not script_path.is_file():
        raise WorkflowError(f"Remote helper script not found: {script_path}")

    ssh_parts = normalize_ssh_parts(
        machine.ssh_command,
        timeout_seconds,
        strict_host_key_checking,
    )
    cmd = [*ssh_parts, "sudo", "-i", "bash", "-s", "--", *script_args]
    return run_cmd(
        cmd,
        max(timeout_seconds, 600),
        logger,
        input_text=script_path.read_text(encoding="utf-8"),
    )


def route_servers_via_gateway(
    machines: List[Machine],
    gateway_id: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> List[Machine]:
    gateway_id = (gateway_id or "").strip()
    if not gateway_id:
        return machines

    gateway = next((machine for machine in machines if machine.machine_id == gateway_id), None)
    if gateway is None:
        raise WorkflowError(f"server_ssh_gateway_id is not in machine_ssh_map.csv: {gateway_id}")
    if gateway.machine_type != "client":
        raise WorkflowError(
            "server_ssh_gateway_id must identify a client so server partitioning/reboots do not remove the gateway"
        )

    gateway_parts = shlex.split(gateway.ssh_command)
    internal_ssh_options = [
        "-o",
        f"ConnectTimeout={timeout_seconds}",
        "-o",
        "BatchMode=yes",
    ]
    if not strict_host_key_checking:
        internal_ssh_options.extend(
            ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null"]
        )

    routed: List[Machine] = []
    for machine in machines:
        if machine.machine_type != "server":
            routed.append(machine)
            continue
        nested_parts = [
            *gateway_parts,
            "sudo",
            "-i",
            "ssh",
            *internal_ssh_options,
            machine.machine_id,
        ]
        routed.append(
            Machine(machine.machine_id, shlex.join(nested_parts), machine.machine_type)
        )

    logger.info(
        "Routing %d server SSH connection(s) through client gateway %s over the private network",
        sum(machine.machine_type == "server" for machine in machines),
        gateway_id,
    )
    return routed


def csv_rows_from_dicts(keys: List[str], items: List[Dict[str, str]]) -> List[Dict[str, str]]:
    output = []
    for item in items:
        row = {k: item.get(k, "") for k in keys}
        output.append(row)
    return output


def validate_ssh_access(
    machines: List[Machine],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
    out_csv: Path,
) -> None:
    logger.info("[1/8] Validating SSH access + root switch for %d machines...", len(machines))
    rows = []
    failed = 0

    for machine in machines:
        result = run_remote_as_root(
            machine,
            "id -u; hostname -s",
            timeout_seconds,
            strict_host_key_checking,
            logger,
        )
        status = "ok"
        detail = ""
        if result.returncode != 0:
            status = "failed"
            detail = result.stderr or result.stdout or f"exit={result.returncode}"
            failed += 1
        else:
            lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
            if not lines or lines[0] != "0":
                status = "failed"
                detail = f"expected root uid=0, got: {result.stdout!r}"
                failed += 1
            else:
                hostname = lines[1] if len(lines) > 1 else ""
                detail = f"uid=0 hostname={hostname}"

        rows.append(
            {
                "id": machine.machine_id,
                "machine_type": machine.machine_type,
                "status": status,
                "detail": detail,
            }
        )
        logger.info("  - %s: %s", machine.machine_id, status)

    write_csv(
        out_csv,
        ["id", "machine_type", "status", "detail"],
        csv_rows_from_dicts(["id", "machine_type", "status", "detail"], rows),
    )

    if failed:
        raise WorkflowError(
            f"SSH/root validation failed for {failed} machine(s). See {out_csv} for details."
        )


def discover_interfaces(
    machines: List[Machine],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
    out_csv: Path,
) -> Dict[str, Dict[str, str]]:
    logger.info("[2/8] Discovering per-machine 10.10.1.x interface names...")
    rows = []
    interface_map: Dict[str, Dict[str, str]] = {}

    cmd = "ip -o -4 addr show"
    for machine in machines:
        result = run_remote_as_root(
            machine,
            cmd,
            timeout_seconds,
            strict_host_key_checking,
            logger,
        )
        if result.returncode != 0:
            raise WorkflowError(
                f"Interface discovery failed for {machine.machine_id}: {result.stderr or result.stdout}"
            )

        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        iface = ""
        cidr = ""
        for line in lines:
            parts = line.split()
            if len(parts) < 4:
                continue
            if parts[2] != "inet":
                continue
            if not parts[3].startswith("10.10.1."):
                continue
            iface = parts[1]
            cidr = parts[3]
            break

        if not iface or not cidr:
            raise WorkflowError(
                f"No 10.10.1.x interface found for {machine.machine_id}."
            )
        ip = cidr.split("/", 1)[0]
        interface_map[machine.machine_id] = {
            "interface": iface,
            "cidr": cidr,
            "ip": ip,
        }
        rows.append(
            {
                "id": machine.machine_id,
                "machine_type": machine.machine_type,
                "interface": iface,
                "ipv4_cidr": cidr,
                "ipv4": ip,
            }
        )
        logger.info("  - %s: %s (%s)", machine.machine_id, iface, cidr)

    write_csv(
        out_csv,
        ["id", "machine_type", "interface", "ipv4_cidr", "ipv4"],
        csv_rows_from_dicts(["id", "machine_type", "interface", "ipv4_cidr", "ipv4"], rows),
    )

    return interface_map


def discover_disk_inventory(
    servers: List[Machine],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
    out_csv: Path,
) -> Dict[str, List[Dict[str, str]]]:
    logger.info("[3/8] Discovering server disks via lsblk...")
    inventory: Dict[str, List[Dict[str, str]]] = {}
    rows = []

    disks_cmd = "lsblk -dn -o NAME,SIZE,TYPE"

    for server in servers:
        result = run_remote_as_root(
            server,
            disks_cmd,
            timeout_seconds,
            strict_host_key_checking,
            logger,
        )
        if result.returncode != 0:
            raise WorkflowError(
                f"Disk discovery failed for {server.machine_id}: {result.stderr or result.stdout}"
            )

        machine_disks: List[Dict[str, str]] = []
        for line in [line.strip() for line in result.stdout.splitlines() if line.strip()]:
            parts = line.split()
            if len(parts) < 3:
                continue
            name, size, disk_type = parts[0], parts[1], parts[2]
            if disk_type != "disk":
                continue
            disk_path = f"/dev/{name}"
            parts_count_result = run_remote_as_root(
                server,
                f"lsblk -nr -o NAME,TYPE {shlex.quote(disk_path)}",
                timeout_seconds,
                strict_host_key_checking,
                logger,
            )
            if parts_count_result.returncode != 0:
                raise WorkflowError(
                    f"Partition count check failed for {server.machine_id}:{disk_path}: "
                    f"{parts_count_result.stderr or parts_count_result.stdout}"
                )
            part_count = 0
            for part_line in [
                item.strip() for item in parts_count_result.stdout.splitlines() if item.strip()
            ]:
                part_fields = part_line.split()
                if len(part_fields) < 2:
                    continue
                if part_fields[1] == "part":
                    part_count += 1
            record = {
                "id": server.machine_id,
                "disk": disk_path,
                "size": size,
                "existing_partition_count": str(part_count),
            }
            machine_disks.append(record)
            rows.append(record)

        inventory[server.machine_id] = machine_disks
        logger.info("  - %s: %d disk(s)", server.machine_id, len(machine_disks))

    write_csv(
        out_csv,
        ["id", "disk", "size", "existing_partition_count"],
        csv_rows_from_dicts(["id", "disk", "size", "existing_partition_count"], rows),
    )

    logger.info("Disk inventory saved to: %s", out_csv)
    return inventory


def parse_partition_plan(
    raw_value: str,
    disk_inventory: Dict[str, List[Dict[str, str]]],
) -> Dict[str, Dict[str, int]]:
    value = (raw_value or "").strip()
    auto_existing_only = value == "AUTO_EXISTING_PARTITIONED_DISKS"
    if not value or value in {"AUTO_ONE_PER_DISK", "AUTO_EXISTING_PARTITIONED_DISKS"}:
        plan: Dict[str, Dict[str, int]] = {}
        for server_id, disks in disk_inventory.items():
            plan[server_id] = {}
            for disk in disks:
                if auto_existing_only:
                    existing = int(disk.get("existing_partition_count", "0"))
                    if existing <= 0:
                        continue
                plan[server_id][disk["disk"]] = 1
        return plan

    try:
        payload = json.loads(value)
    except json.JSONDecodeError as exc:
        raise WorkflowError(
            "partition_targets_json must be AUTO_EXISTING_PARTITIONED_DISKS, "
            "AUTO_ONE_PER_DISK, or a JSON object"
        ) from exc

    if not isinstance(payload, dict):
        raise WorkflowError("partition_targets_json must be a JSON object")

    plan: Dict[str, Dict[str, int]] = {}
    for server_id, disk_map in payload.items():
        if server_id not in disk_inventory:
            raise WorkflowError(f"partition plan contains unknown server: {server_id}")
        if not isinstance(disk_map, dict):
            raise WorkflowError(f"partition plan for {server_id} must be an object")
        plan[server_id] = {}
        known_disks = {item["disk"] for item in disk_inventory[server_id]}
        for disk, count in disk_map.items():
            if disk not in known_disks:
                raise WorkflowError(f"partition plan has unknown disk for {server_id}: {disk}")
            try:
                parsed_count = int(count)
            except (TypeError, ValueError) as exc:
                raise WorkflowError(
                    f"partition count for {server_id}:{disk} must be integer"
                ) from exc
            if parsed_count < 0:
                raise WorkflowError(f"partition count for {server_id}:{disk} must be >= 0")
            plan[server_id][disk] = parsed_count

    for server_id in disk_inventory:
        plan.setdefault(server_id, {})

    return plan


def write_partition_plan_csv(out_csv: Path, plan: Dict[str, Dict[str, int]]) -> None:
    rows = []
    for server_id in sorted(plan.keys()):
        for disk in sorted(plan[server_id].keys()):
            rows.append(
                {
                    "id": server_id,
                    "disk": disk,
                    "logical_partitions_requested": str(plan[server_id][disk]),
                }
            )
    write_csv(out_csv, ["id", "disk", "logical_partitions_requested"], rows)


def build_partition_cmd(disk: str, logical_count: int) -> str:
    quoted_disk = shlex.quote(disk)
    return f"""
DISK={quoted_disk}
TARGET_COUNT={logical_count}

if lsblk -nr -o TYPE "$DISK" | grep -qx part; then
  echo "ERROR: refusing to partition non-empty disk $DISK" >&2
  exit 1
fi

START_MIB=1
DISK_END_MIB=$(( $(blockdev --getsize64 "$DISK") / 1024 / 1024 ))
END_LIMIT=$((DISK_END_MIB - 1))
USABLE=$((END_LIMIT - START_MIB + 1))
CHUNK=$((USABLE / TARGET_COUNT))
if (( CHUNK < 8 )); then
  echo "ERROR: per-partition chunk too small (${{CHUNK}} MiB)." >&2
  exit 1
fi

parted -s "$DISK" mklabel gpt
CUR=$START_MIB
for ((IDX=1; IDX<=TARGET_COUNT; IDX++)); do
  if (( IDX == TARGET_COUNT )); then
    END=$END_LIMIT
  else
    END=$((CUR + CHUNK - 1))
  fi
  parted -s "$DISK" mkpart primary "${{CUR}}MiB" "${{END}}MiB"
  CUR=$((END + 1))
done

partprobe "$DISK" || true
udevadm settle || true
lsblk -nr -o NAME,TYPE,SIZE "$DISK"
""".strip()


def apply_partitioning(
    servers_by_id: Dict[str, Machine],
    plan: Dict[str, Dict[str, int]],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    reboot_after_partitioning: bool,
    reboot_wait_seconds: int,
    logger: logging.Logger,
) -> None:
    logger.info("[4/8] Applying partition plan (destructive step)...")

    touched_servers = set()
    for server_id in sorted(plan.keys()):
        machine = servers_by_id.get(server_id)
        if not machine:
            continue
        for disk, logical_count in sorted(plan[server_id].items()):
            if logical_count <= 0:
                continue
            partitions = list_disk_partitions(
                machine,
                disk,
                timeout_seconds,
                strict_host_key_checking,
                logger,
            )
            viable = viable_partition_targets(partitions)
            if len(viable) >= logical_count:
                logger.info(
                    "  - %s %s already has %d viable target partition(s); preserving disk",
                    server_id,
                    disk,
                    len(viable),
                )
                continue
            if partitions:
                raise WorkflowError(
                    f"Refusing to repartition non-empty disk {server_id}:{disk}: "
                    f"found {len(partitions)} partition(s) but only {len(viable)} viable target(s). "
                    "Use an explicit, reviewed partition plan instead."
                )
            logger.info("  - %s %s -> %d logical partition(s)", server_id, disk, logical_count)
            cmd = build_partition_cmd(disk, logical_count)
            result = run_remote_as_root(
                machine,
                cmd,
                max(timeout_seconds, 180),
                strict_host_key_checking,
                logger,
            )
            if result.returncode != 0:
                raise WorkflowError(
                    f"Partitioning failed for {server_id}:{disk}: {result.stderr or result.stdout}"
                )
            touched_servers.add(server_id)

    if reboot_after_partitioning and touched_servers:
        logger.info("Rebooting touched servers: %s", ", ".join(sorted(touched_servers)))
        for server_id in sorted(touched_servers):
            machine = servers_by_id[server_id]
            reboot_cmd = "nohup bash -lc 'sleep 2; reboot' >/dev/null 2>&1 &"
            result = run_remote_as_root(
                machine,
                reboot_cmd,
                timeout_seconds,
                strict_host_key_checking,
                logger,
            )
            if result.returncode != 0:
                raise WorkflowError(
                    f"Failed to trigger reboot on {server_id}: {result.stderr or result.stdout}"
                )

        logger.info("Waiting %d seconds for reboot cycle...", reboot_wait_seconds)
        time.sleep(reboot_wait_seconds)

        for server_id in sorted(touched_servers):
            machine = servers_by_id[server_id]
            ok = False
            for attempt in range(1, 13):
                result = run_remote_as_root(
                    machine,
                    "id -u",
                    timeout_seconds,
                    strict_host_key_checking,
                    logger,
                )
                if result.returncode == 0 and result.stdout.strip().splitlines()[:1] == ["0"]:
                    ok = True
                    logger.info("  - %s is reachable after reboot (attempt %d)", server_id, attempt)
                    break
                time.sleep(10)
            if not ok:
                raise WorkflowError(f"{server_id} did not return after reboot")


def split_device_index(device_path: str) -> Tuple[str, int]:
    match = re.search(r"(.*?)(\d+)$", device_path)
    if not match:
        return (device_path, -1)
    return (match.group(1), int(match.group(2)))


def list_disk_partitions(
    machine: Machine,
    disk: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> List[Tuple[str, str, int]]:
    cmd = f"lsblk -brnpo NAME,TYPE,SIZE,MOUNTPOINT {shlex.quote(disk)}"
    result = run_remote_as_root(
        machine,
        cmd,
        timeout_seconds,
        strict_host_key_checking,
        logger,
    )
    if result.returncode != 0:
        raise WorkflowError(
            f"Failed to list partitions for {machine.machine_id}:{disk}: {result.stderr or result.stdout}"
        )

    out = []
    for line in [line.strip() for line in result.stdout.splitlines() if line.strip()]:
        fields = line.split(None, 3)
        if len(fields) < 3:
            continue
        name = fields[0]
        field_type = fields[1]
        try:
            size_bytes = int(fields[2])
        except ValueError:
            size_bytes = 0
        if field_type != "part":
            continue
        mountpoint = fields[3] if len(fields) > 3 else ""
        out.append((name, mountpoint, size_bytes))

    out.sort(key=lambda item: split_device_index(item[0]))
    return out


def viable_partition_targets(
    partitions: List[Tuple[str, str, int]],
) -> List[Tuple[str, int]]:
    viable = []
    for name, mountpoint, size_bytes in partitions:
        if size_bytes < 32 * 1024 * 1024:
            continue
        if mountpoint and not mountpoint.startswith("/mnt/"):
            continue
        viable.append((name, size_bytes))
    viable.sort(key=lambda item: (item[1], split_device_index(item[0])[1]))
    return viable


def projected_target_partitions(disk: str, count: int) -> List[str]:
    separator = "p" if disk[-1:].isdigit() else ""
    return [f"{disk}{separator}{index}" for index in range(1, 1 + count)]


def validate_and_select_partitions(
    servers_by_id: Dict[str, Machine],
    plan: Dict[str, Dict[str, int]],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
    out_csv: Path,
    project_blank_disks: bool = False,
) -> Dict[str, Dict[str, List[str]]]:
    logger.info("[5/8] Validating partition availability after optional reboot...")
    selected: Dict[str, Dict[str, List[str]]] = {}
    rows = []

    for server_id in sorted(plan.keys()):
        machine = servers_by_id.get(server_id)
        if not machine:
            continue
        selected[server_id] = {}
        for disk, expected in sorted(plan[server_id].items()):
            partitions = list_disk_partitions(
                machine,
                disk,
                timeout_seconds,
                strict_host_key_checking,
                logger,
            )
            all_parts = [name for name, _, _ in partitions]

            viable = viable_partition_targets(partitions)

            target_parts = []
            if expected > 0:
                source = [name for name, _ in viable] if len(viable) >= expected else []
                target_parts = source[-expected:] if len(source) >= expected else []

            status = "ok" if expected == 0 or len(target_parts) == expected else "insufficient"
            if (
                status == "insufficient"
                and project_blank_disks
                and expected > 0
                and not partitions
            ):
                target_parts = projected_target_partitions(disk, expected)
                status = "planned_create"
            selected[server_id][disk] = target_parts

            rows.append(
                {
                    "id": server_id,
                    "disk": disk,
                    "expected_lustre_partitions": str(expected),
                    "detected_partitions": " ".join(all_parts),
                    "selected_partitions": " ".join(target_parts),
                    "status": status,
                }
            )

    write_csv(
        out_csv,
        [
            "id",
            "disk",
            "expected_lustre_partitions",
            "detected_partitions",
            "selected_partitions",
            "status",
        ],
        rows,
    )

    insufficient = [row for row in rows if row["status"] == "insufficient"]
    if insufficient:
        raise WorkflowError(
            f"Partition validation failed for {len(insufficient)} disk(s). See {out_csv}."
        )

    return selected


def flatten_selected_partitions(
    selected: Dict[str, Dict[str, List[str]]]
) -> Dict[str, List[str]]:
    flattened: Dict[str, List[str]] = {}
    for server_id in sorted(selected.keys()):
        devices: List[str] = []
        for disk in sorted(selected[server_id].keys()):
            devices.extend(sorted(selected[server_id][disk], key=lambda d: split_device_index(d)))
        flattened[server_id] = devices
    return flattened


def pop_device(pool: Dict[str, List[str]], server_id: str) -> str:
    if server_id not in pool or not pool[server_id]:
        raise WorkflowError(f"No remaining partition device on {server_id}")
    return pool[server_id].pop(0)


def build_mount_plan(
    server_ids_ordered: List[str],
    selected: Dict[str, Dict[str, List[str]]],
    mgt_server_id: str,
    mdt_count: int,
    ost_count: int,
) -> List[Dict[str, str]]:
    pool = flatten_selected_partitions(selected)
    for server_id in server_ids_ordered:
        pool.setdefault(server_id, [])

    if mgt_server_id not in pool:
        raise WorkflowError(f"MGT server not found in partition pool: {mgt_server_id}")

    mount_plan: List[Dict[str, str]] = []

    mgt_device = pop_device(pool, mgt_server_id)
    mount_plan.append(
        {
            "role": "MGT",
            "index": "0",
            "machine_id": mgt_server_id,
            "device": mgt_device,
            "mount_point": "/mnt/mgt",
        }
    )

    remaining_mdt = mdt_count
    mdt_index = 0

    if remaining_mdt > 0:
        while remaining_mdt > 0 and pool[mgt_server_id]:
            dev = pop_device(pool, mgt_server_id)
            mount_plan.append(
                {
                    "role": "MDT",
                    "index": str(mdt_index),
                    "machine_id": mgt_server_id,
                    "device": dev,
                    "mount_point": f"/mnt/mdt{mdt_index}",
                }
            )
            mdt_index += 1
            remaining_mdt -= 1

    if remaining_mdt > 0:
        for server_id in server_ids_ordered:
            if server_id == mgt_server_id:
                continue
            while remaining_mdt > 0 and pool.get(server_id):
                dev = pop_device(pool, server_id)
                mount_plan.append(
                    {
                        "role": "MDT",
                        "index": str(mdt_index),
                        "machine_id": server_id,
                        "device": dev,
                        "mount_point": f"/mnt/mdt{mdt_index}",
                    }
                )
                mdt_index += 1
                remaining_mdt -= 1
            if remaining_mdt == 0:
                break

    if remaining_mdt > 0:
        raise WorkflowError(
            f"Insufficient partitions for MDT creation. Still need {remaining_mdt} MDT device(s)."
        )

    remaining_ost = ost_count
    ost_index = 0
    for server_id in server_ids_ordered:
        while remaining_ost > 0 and pool.get(server_id):
            dev = pop_device(pool, server_id)
            mount_plan.append(
                {
                    "role": "OST",
                    "index": str(ost_index),
                    "machine_id": server_id,
                    "device": dev,
                    "mount_point": f"/mnt/ost{ost_index}",
                }
            )
            ost_index += 1
            remaining_ost -= 1
        if remaining_ost == 0:
            break

    if remaining_ost > 0:
        raise WorkflowError(
            f"Insufficient partitions for OST creation. Still need {remaining_ost} OST device(s)."
        )

    return mount_plan


def write_mount_plan_csv(out_csv: Path, rows: List[Dict[str, str]]) -> None:
    write_csv(
        out_csv,
        ["role", "index", "machine_id", "device", "mount_point"],
        rows,
    )


def configure_lnet(
    machine: Machine,
    interface_name: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> None:
    cmd = (
        f"echo \"options lnet networks=tcp({interface_name})\" > /etc/modprobe.d/lustre.conf; "
        "modprobe lnet || true; modprobe lustre || true"
    )
    result = run_remote_as_root(
        machine,
        cmd,
        timeout_seconds,
        strict_host_key_checking,
        logger,
    )
    if result.returncode != 0:
        raise WorkflowError(
            f"Failed to configure lnet on {machine.machine_id}: {result.stderr or result.stdout}"
        )


def build_mkfs_cmd(role: str, index: str, device: str, fs_name: str, mgs_nid: str) -> str:
    if role == "MGT":
        return f"mkfs.lustre --mgs --reformat {shlex.quote(device)}"
    if role == "MDT":
        return (
            f"mkfs.lustre --fsname={shlex.quote(fs_name)} --mgsnode={shlex.quote(mgs_nid)} "
            f"--mdt --index={shlex.quote(index)} --reformat {shlex.quote(device)}"
        )
    if role == "OST":
        return (
            f"mkfs.lustre --fsname={shlex.quote(fs_name)} --mgsnode={shlex.quote(mgs_nid)} "
            f"--ost --index={shlex.quote(index)} --reformat {shlex.quote(device)}"
        )
    raise WorkflowError(f"Unknown mount role: {role}")


def build_mount_cmd(device: str, mount_point: str) -> str:
    return (
        f"mkdir -p {shlex.quote(mount_point)}; "
        f"mount -t lustre {shlex.quote(device)} {shlex.quote(mount_point)}"
    )


def build_server_target_cmd(device: str, mount_point: str, mkfs_cmd: str = "") -> str:
    quoted_device = shlex.quote(device)
    quoted_mount = shlex.quote(mount_point)
    mkfs_prefix = f"{mkfs_cmd}; " if mkfs_cmd else ""
    return (
        f"mkdir -p {quoted_mount}; "
        f'current="$(findmnt -rn -o SOURCE --mountpoint {quoted_mount} || true)"; '
        f'if [ "$current" = "{quoted_device}" ]; then '
        f'  echo "already mounted: {device} -> {mount_point}"; '
        f"  exit 0; "
        f"fi; "
        f'if [ -n "$current" ]; then '
        f'  echo "mount point {mount_point} already uses $current" >&2; '
        f"  exit 1; "
        f"fi; "
        f"{mkfs_prefix}"
        f"mount -t lustre {quoted_device} {quoted_mount}"
    )


def build_client_mount_cmd(mgs_nid: str, fs_name: str) -> str:
    mount_point = f"/mnt/{fs_name}"
    source = f"{mgs_nid}:/{fs_name}"
    quoted_mount = shlex.quote(mount_point)
    quoted_source = shlex.quote(source)
    return (
        f"mkdir -p {quoted_mount}; "
        f'current="$(findmnt -rn -o SOURCE --mountpoint {quoted_mount} || true)"; '
        f'if [ "$current" = "{source}" ]; then '
        f'  echo "already mounted: {source} -> {mount_point}"; '
        f"  exit 0; "
        f"fi; "
        f'if [ -n "$current" ]; then '
        f'  echo "mount point {mount_point} already uses $current" >&2; '
        f"  exit 1; "
        f"fi; "
        f"mount -t lustre {quoted_source} {quoted_mount}"
    )


def build_busy_unmount_cmd(mount_point: str) -> str:
    return (
        f"MP={shlex.quote(mount_point)}; "
        "is_mounted() { awk -v mp=\"$MP\" '$2==mp {found=1} END{exit found?0:1}' /proc/mounts; }; "
        "if ! is_mounted; then exit 0; fi; "
        "attempt=1; "
        "while [ \"$attempt\" -le 4 ]; do "
        "  err=''; "
        "  if err=$(umount \"$MP\" 2>&1); then exit 0; fi; "
        "  echo \"umount attempt ${attempt} failed on $MP: $err\" >&2; "
        "  if printf '%s' \"$err\" | grep -Eqi 'busy|target is busy|in use'; then "
        "    if command -v fuser >/dev/null 2>&1; then fuser -km \"$MP\" || true; fi; "
        "    if command -v lsof >/dev/null 2>&1; then "
        "      pids=$(lsof -t +f -- \"$MP\" 2>/dev/null | sort -u | tr '\\n' ' '); "
        "      if [ -n \"$pids\" ]; then kill -TERM $pids || true; sleep 1; kill -KILL $pids || true; fi; "
        "    fi; "
        "    sleep 2; "
        "  else "
        "    sleep 1; "
        "  fi; "
        "  attempt=$((attempt + 1)); "
        "done; "
        "if is_mounted; then umount -l \"$MP\" || true; fi; "
        "if is_mounted; then echo \"failed to unmount $MP\" >&2; exit 1; fi"
    )


def split_mount_plan_roles(
    mount_plan: List[Dict[str, str]],
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]], List[Dict[str, str]]]:
    def _index_key(item: Dict[str, str]) -> int:
        try:
            return int(item["index"])
        except (TypeError, ValueError):
            return 0

    mgt_items = sorted((i for i in mount_plan if i["role"] == "MGT"), key=_index_key)
    mdt_items = sorted((i for i in mount_plan if i["role"] == "MDT"), key=_index_key)
    ost_items = sorted((i for i in mount_plan if i["role"] == "OST"), key=_index_key)
    unknown_roles = sorted({i.get("role", "") for i in mount_plan} - {"MGT", "MDT", "OST"})

    if unknown_roles:
        raise WorkflowError(f"Unknown role(s) in mount plan: {', '.join(unknown_roles)}")
    if not mgt_items:
        raise WorkflowError("Mount plan is missing required MGT entry.")
    if len(mgt_items) != 1:
        raise WorkflowError(f"Mount plan expected exactly 1 MGT, found {len(mgt_items)}.")

    return mgt_items, mdt_items, ost_items


def run_remote_step_or_fail(
    machine: Machine,
    description: str,
    cmd: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> None:
    logger.info("  - %s on %s", description, machine.machine_id)
    result = run_remote_as_root(
        machine,
        cmd,
        timeout_seconds,
        strict_host_key_checking,
        logger,
    )
    if result.returncode != 0:
        raise WorkflowError(
            f"{description} failed on {machine.machine_id}: {result.stderr or result.stdout}"
        )


def run_parallel_remote_jobs(
    jobs: List[Tuple[str, Machine, str]],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
    phase_label: str,
    max_workers_limit: int = 32,
) -> List[str]:
    if not jobs:
        return []

    max_workers = max(1, min(len(jobs), max_workers_limit, 32))
    logger.info(
        "  - %s in parallel (%d job(s), max_workers=%d)",
        phase_label,
        len(jobs),
        max_workers,
    )

    failures: List[str] = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(
                run_remote_as_root,
                machine,
                cmd,
                timeout_seconds,
                strict_host_key_checking,
                logger,
            ): job_name
            for job_name, machine, cmd in jobs
        }
        for future in as_completed(future_map):
            job_name = future_map[future]
            try:
                result = future.result()
            except Exception as exc:  # pragma: no cover - defensive path
                logger.error("    * %s: exception (%s)", job_name, exc)
                failures.append(f"{job_name}: {exc}")
                continue

            if result.returncode != 0:
                detail = result.stderr or result.stdout or f"exit={result.returncode}"
                logger.error("    * %s: failed", job_name)
                failures.append(f"{job_name}: {detail}")
            else:
                logger.info("    * %s: ok", job_name)

    return failures


def run_parallel_remote_jobs_or_fail(
    jobs: List[Tuple[str, Machine, str]],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
    phase_label: str,
    max_workers_limit: int = 32,
) -> None:
    failures = run_parallel_remote_jobs(
        jobs,
        timeout_seconds,
        strict_host_key_checking,
        logger,
        phase_label,
        max_workers_limit,
    )
    if failures:
        raise WorkflowError(
            f"{phase_label} failed for {len(failures)} job(s): " + " | ".join(failures)
        )


def execute_unmount_plan(
    machines_by_id: Dict[str, Machine],
    client_ids: List[str],
    mount_plan: List[Dict[str, str]],
    fs_name: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    max_parallel_server_jobs: int,
    logger: logging.Logger,
) -> None:
    logger.info(
        "[7/8] Executing Lustre unmount plan (clients -> OST -> MDT -> MGT) with busy-process cleanup..."
    )

    mgt_items, mdt_items, ost_items = split_mount_plan_roles(mount_plan)
    mgt_item = mgt_items[0]

    client_jobs: List[Tuple[str, Machine, str]] = []
    for client_id in client_ids:
        machine = machines_by_id[client_id]
        mount_point = f"/mnt/{fs_name}"
        client_jobs.append(
            (
                f"client unmount {client_id}",
                machine,
                build_busy_unmount_cmd(mount_point),
            )
        )

    run_parallel_remote_jobs_or_fail(
        client_jobs,
        max(timeout_seconds, 120),
        strict_host_key_checking,
        logger,
        "Client unmounts",
    )

    def _safe_index(item: Dict[str, str]) -> int:
        try:
            return int(item.get("index", "0"))
        except (TypeError, ValueError):
            return 0

    ost_jobs: List[Tuple[str, Machine, str]] = []
    for item in sorted(ost_items, key=_safe_index, reverse=True):
        machine = machines_by_id[item["machine_id"]]
        ost_jobs.append(
            (
                f"OST unmount index={item['index']} machine={item['machine_id']}",
                machine,
                build_busy_unmount_cmd(item["mount_point"]),
            )
        )

    run_parallel_remote_jobs_or_fail(
        ost_jobs,
        max(timeout_seconds, 240),
        strict_host_key_checking,
        logger,
        "OST unmounts",
        max_parallel_server_jobs,
    )

    mdt_jobs: List[Tuple[str, Machine, str]] = []
    for item in sorted(mdt_items, key=_safe_index, reverse=True):
        machine = machines_by_id[item["machine_id"]]
        mdt_jobs.append(
            (
                f"MDT unmount index={item['index']} machine={item['machine_id']}",
                machine,
                build_busy_unmount_cmd(item["mount_point"]),
            )
        )

    run_parallel_remote_jobs_or_fail(
        mdt_jobs,
        max(timeout_seconds, 240),
        strict_host_key_checking,
        logger,
        "MDT unmounts",
        max_parallel_server_jobs,
    )

    mgt_machine = machines_by_id[mgt_item["machine_id"]]
    run_remote_step_or_fail(
        mgt_machine,
        f"MGT unmount index={mgt_item['index']} machine={mgt_item['machine_id']}",
        build_busy_unmount_cmd(mgt_item["mount_point"]),
        max(timeout_seconds, 240),
        strict_host_key_checking,
        logger,
    )


def resolve_mount_plan_from_live_mounts(
    machines_by_id: Dict[str, Machine],
    server_ids: List[str],
    mount_plan: List[Dict[str, str]],
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> List[Dict[str, str]]:
    logger.info("Resolving mount devices from currently mounted Lustre targets before unmount...")
    live_by_machine: Dict[str, Dict[str, str]] = {}
    for server_id in server_ids:
        machine = machines_by_id[server_id]
        result = run_remote_as_root(
            machine,
            "findmnt -rn -t lustre -o TARGET,SOURCE",
            timeout_seconds,
            strict_host_key_checking,
            logger,
        )
        if result.returncode != 0:
            raise WorkflowError(
                f"Failed to inspect live Lustre mounts on {server_id}: {result.stderr or result.stdout}"
            )
        m: Dict[str, str] = {}
        for line in (result.stdout or "").splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            target = parts[0]
            source = parts[1]
            m[target] = source
        live_by_machine[server_id] = m

    unresolved: List[str] = []
    resolved: List[Dict[str, str]] = []
    for item in mount_plan:
        machine_id = item["machine_id"]
        mount_point = item["mount_point"]
        current_source = live_by_machine.get(machine_id, {}).get(mount_point, "")
        if not current_source.startswith("/dev/"):
            unresolved.append(f"{item['role']}[{item['index']}] {machine_id}:{mount_point}")
            continue
        updated = dict(item)
        updated["device"] = current_source
        resolved.append(updated)

    if unresolved:
        raise WorkflowError(
            "Could not resolve all server target devices from live mounts for remount workflow: "
            + ", ".join(unresolved)
            + ". Use mount_operation=format_and_mount if the filesystem is currently down."
        )

    logger.info("Resolved %d/%d target devices from live mounts.", len(resolved), len(mount_plan))
    return resolved


def verify_clients_lfs_df(
    machines_by_id: Dict[str, Machine],
    client_ids: List[str],
    fs_name: str,
    expected_ost_count: int,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
    client_report_path: Path,
) -> None:
    logger.info("[8/8] Verifying mount with lfs df -h from clients...")
    lines: List[str] = []
    ost_pattern = re.compile(rf"{re.escape(fs_name)}-OST[0-9a-fA-F]+_UUID")

    for client_id in client_ids:
        machine = machines_by_id[client_id]
        result = None
        visible_ost_count = 0
        for attempt in range(1, 6):
            result = run_remote_as_root(
                machine,
                "lfs df -h",
                timeout_seconds,
                strict_host_key_checking,
                logger,
            )
            visible_ost_count = len(set(ost_pattern.findall(result.stdout or "")))
            if result.returncode == 0 and visible_ost_count >= expected_ost_count:
                break
            if attempt < 5:
                logger.warning(
                    "  - %s sees %d/%d expected OSTs; retrying verification (%d/5)",
                    client_id,
                    visible_ost_count,
                    expected_ost_count,
                    attempt,
                )
                time.sleep(3)

        assert result is not None
        status = (
            "ok"
            if result.returncode == 0 and visible_ost_count >= expected_ost_count
            else "failed"
        )
        lines.append(f"[{client_id}] status={status}")
        lines.append(result.stdout or result.stderr or "(no output)")
        lines.append("")
        if status != "ok":
            raise WorkflowError(
                f"Client verification failed on {client_id}: "
                f"visible_osts={visible_ost_count} expected_osts={expected_ost_count}; "
                f"{result.stderr or result.stdout}"
            )

    client_report_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Client verification report: %s", client_report_path)


def execute_mount_plan(
    machines_by_id: Dict[str, Machine],
    server_ids: List[str],
    client_ids: List[str],
    interface_map: Dict[str, Dict[str, str]],
    mount_plan: List[Dict[str, str]],
    fs_name: str,
    mgs_nid: str,
    format_targets: bool,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    verify_client_lfs_df: bool,
    allow_degraded_ost_mounts: bool,
    max_parallel_server_jobs: int,
    logger: logging.Logger,
    client_report_path: Path,
) -> None:
    logger.info("[7/8] Executing Lustre mount plan...")
    logger.info("  - format_targets=%s", "yes" if format_targets else "no")

    for machine_id in [*server_ids, *client_ids]:
        machine = machines_by_id[machine_id]
        iface = interface_map[machine_id]["interface"]
        logger.info("  - lnet config on %s -> %s", machine_id, iface)
        configure_lnet(
            machine,
            iface,
            timeout_seconds,
            strict_host_key_checking,
            logger,
        )

    mgt_items, mdt_items, ost_items = split_mount_plan_roles(mount_plan)

    # For new filesystems, Lustre startup sequence is MGS -> MDS -> OSS -> Client.
    # Implement as: mkfs MGT, mkfs MDT(s), mount MGT, mount MDT(s), then parallel OST + clients.
    mgt_item = mgt_items[0]
    mgt_machine = machines_by_id[mgt_item["machine_id"]]

    mgt_mkfs = ""
    if format_targets:
        mgt_mkfs = build_mkfs_cmd(
            mgt_item["role"],
            mgt_item["index"],
            mgt_item["device"],
            fs_name,
            mgs_nid,
        )

    mgt_mount = build_server_target_cmd(mgt_item["device"], mgt_item["mount_point"], mgt_mkfs)
    run_remote_step_or_fail(
        mgt_machine,
        f"ensure MGT index={mgt_item['index']} at {mgt_item['mount_point']}",
        mgt_mount,
        max(timeout_seconds, 240),
        strict_host_key_checking,
        logger,
    )

    for item in mdt_items:
        machine = machines_by_id[item["machine_id"]]
        mdt_mkfs = ""
        if format_targets:
            mdt_mkfs = build_mkfs_cmd(item["role"], item["index"], item["device"], fs_name, mgs_nid)
        mdt_mount = build_server_target_cmd(item["device"], item["mount_point"], mdt_mkfs)
        run_remote_step_or_fail(
            machine,
            f"ensure MDT index={item['index']} at {item['mount_point']}",
            mdt_mount,
            max(timeout_seconds, 240),
            strict_host_key_checking,
            logger,
        )

    ost_jobs: List[Tuple[str, Machine, str]] = []
    for item in ost_items:
        machine = machines_by_id[item["machine_id"]]
        mkfs_cmd = ""
        if format_targets:
            mkfs_cmd = build_mkfs_cmd(item["role"], item["index"], item["device"], fs_name, mgs_nid)
        cmd = build_server_target_cmd(item["device"], item["mount_point"], mkfs_cmd)
        job_name = f"ost index={item['index']} machine={item['machine_id']}"
        ost_jobs.append((job_name, machine, cmd))

    ost_phase_label = "OST mkfs+mount" if format_targets else "OST mounts"
    ost_failures: List[str] = []
    if allow_degraded_ost_mounts:
        ost_failures = run_parallel_remote_jobs(
            ost_jobs,
            max(timeout_seconds, 240),
            strict_host_key_checking,
            logger,
            ost_phase_label,
            max_parallel_server_jobs,
        )
        if len(ost_failures) == len(ost_jobs):
            raise WorkflowError(
                f"{ost_phase_label} failed for all {len(ost_failures)} job(s): "
                + " | ".join(ost_failures)
            )
        if ost_failures:
            logger.warning(
                "Continuing with degraded OST set after %d failure(s): %s",
                len(ost_failures),
                " | ".join(ost_failures),
            )
    else:
        run_parallel_remote_jobs_or_fail(
            ost_jobs,
            max(timeout_seconds, 240),
            strict_host_key_checking,
            logger,
            ost_phase_label,
            max_parallel_server_jobs,
        )

    client_jobs: List[Tuple[str, Machine, str]] = []
    for client_id in client_ids:
        machine = machines_by_id[client_id]
        cmd = build_client_mount_cmd(mgs_nid, fs_name)
        client_jobs.append((f"client mount {client_id}", machine, cmd))

    run_parallel_remote_jobs_or_fail(
        client_jobs,
        max(timeout_seconds, 120),
        strict_host_key_checking,
        logger,
        "Client mounts",
    )

    if verify_client_lfs_df:
        verify_clients_lfs_df(
            machines_by_id,
            client_ids,
            fs_name,
            len(ost_jobs) - len(ost_failures),
            timeout_seconds,
            strict_host_key_checking,
            logger,
            client_report_path,
        )


def run_optional_script(
    enabled: bool,
    label: str,
    cmd: List[str],
    timeout_seconds: int,
    logger: logging.Logger,
) -> None:
    if not enabled:
        logger.info("Optional step skipped: %s", label)
        return
    logger.info("Running optional step: %s", label)
    result = run_cmd(cmd, max(timeout_seconds, 600), logger)
    if result.returncode != 0:
        raise WorkflowError(f"Optional step failed ({label}): {result.stderr or result.stdout}")


def validate_optional_prerequisites(
    machines_by_id: Dict[str, Machine],
    clients: List[Machine],
    optional_mpich: bool,
    optional_darshan: bool,
    optional_globus: bool,
    optional_sw_inventory: bool,
    sw_inventory_machine_id: str,
    globus_owner_user: str,
    darshan_version: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
    out_csv: Path,
) -> None:
    logger.info("[preflight] Validating optional-step prerequisites without changing machines...")
    checks: List[Tuple[str, str, str]] = []

    if optional_mpich:
        for client in clients:
            checks.append(
                (
                    client.machine_id,
                    "mpich",
                    "command -v mpiexec >/dev/null; command -v ssh-keygen >/dev/null; "
                    "command -v base64 >/dev/null",
                )
            )

    if optional_darshan:
        setup_dir = "/custom-install/scripts/io_profiler_setup_scripts"
        checks.append(
            (
                "node0",
                "darshan",
                f"test -f {setup_dir}/darshan_runtime_setup.sh; "
                f"test -f {setup_dir}/darshan_util_setup.sh; "
                f"grep -q '^DARSHAN_VERSION=' {setup_dir}/darshan_runtime_setup.sh; "
                f"grep -q '^DARSHAN_VERSION=' {setup_dir}/darshan_util_setup.sh; "
                "command -v git >/dev/null; command -v autoconf >/dev/null; "
                "command -v automake >/dev/null; command -v libtoolize >/dev/null; "
                "command -v make >/dev/null; command -v mpicc >/dev/null; "
                f"git ls-remote --exit-code --tags https://github.com/darshan-hpc/darshan.git "
                f"refs/tags/{shlex.quote(darshan_version)} >/dev/null",
            )
        )

    if optional_globus:
        checks.append(
            (
                "node0",
                "globus",
                f"id {shlex.quote(globus_owner_user)} >/dev/null; "
                "command -v wget >/dev/null; command -v tar >/dev/null; "
                "test -d /custom-install; test -w /custom-install",
            )
        )

    if optional_sw_inventory:
        checks.append((sw_inventory_machine_id, "software_inventory", "command -v python3 >/dev/null"))

    rows: List[Dict[str, str]] = []
    failed = 0
    for machine_id, component, remote_cmd in checks:
        machine = machines_by_id.get(machine_id)
        if machine is None:
            status = "failed"
            detail = f"machine_id {machine_id} is not present in machine_ssh_map.csv"
            failed += 1
        else:
            result = run_remote_as_root(
                machine,
                remote_cmd,
                timeout_seconds,
                strict_host_key_checking,
                logger,
            )
            status = "ok" if result.returncode == 0 else "failed"
            detail = result.stderr or result.stdout
            if result.returncode != 0:
                failed += 1
        rows.append(
            {
                "machine_id": machine_id,
                "component": component,
                "status": status,
                "detail": detail,
            }
        )
        logger.info("  - %s/%s: %s", machine_id, component, status)

    write_csv(out_csv, ["machine_id", "component", "status", "detail"], rows)
    if failed:
        raise WorkflowError(
            f"Optional prerequisite validation failed for {failed} check(s). See {out_csv}."
        )


def normalize_mgs_nid(raw_value: str, mgt_ip: str) -> str:
    value = (raw_value or "").strip()
    if not value or value.upper() == "AUTO":
        return f"{mgt_ip}@tcp"
    if "@" in value:
        return value
    return f"{value}@tcp"


def normalize_mount_operation(raw_value: str) -> str:
    value = (raw_value or "format_and_mount").strip().lower().replace("-", "_")
    allowed = {
        "format_and_mount",
        "unmount_remount",
        "unmount_reformat_remount",
    }
    if value in allowed:
        return value
    raise WorkflowError(
        "Invalid mount_operation. Expected one of: format_and_mount, "
        "unmount_remount, unmount_reformat_remount"
    )


def extract_user_from_ssh_command(ssh_command: str) -> str:
    """Best-effort SSH username extraction from machine_ssh_map ssh_command."""
    try:
        parts = shlex.split(ssh_command)
    except ValueError:
        return ""
    if not parts or parts[0] != "ssh":
        return ""

    if "-l" in parts:
        idx = parts.index("-l")
        if idx + 1 < len(parts):
            return parts[idx + 1]

    target = parts[-1]
    if "@" in target:
        return target.split("@", 1)[0]
    return ""


def infer_globus_owner_user(machines: List[Machine], logger: logging.Logger) -> str:
    """Infer Globus owner from SSH map; fallback to local env; final fallback is mrashid2."""
    node0 = next((m for m in machines if m.machine_id == "node0"), None)
    if node0:
        node0_user = extract_user_from_ssh_command(node0.ssh_command)
        if node0_user:
            logger.info("Globus owner user inferred from node0 ssh_command: %s", node0_user)
            return node0_user

    users = []
    for machine in machines:
        user = extract_user_from_ssh_command(machine.ssh_command)
        if user:
            users.append(user)

    if users:
        unique_users = sorted(set(users))
        selected = unique_users[0]
        if len(unique_users) > 1:
            logger.warning(
                "Multiple SSH users found in machine_ssh_map.csv (%s); selecting %s for Globus owner.",
                ",".join(unique_users),
                selected,
            )
        else:
            logger.info("Globus owner user inferred from machine_ssh_map.csv: %s", selected)
        return selected

    env_user = (os.environ.get("SUDO_USER") or os.environ.get("USER") or "").strip()
    if env_user:
        logger.warning(
            "Could not infer SSH user from machine_ssh_map.csv; using local environment user: %s",
            env_user,
        )
        return env_user

    logger.warning(
        "Could not infer Globus owner user from SSH map or environment; using fallback default: mrashid2"
    )
    return "mrashid2"


def run_workflow(orchestrator_dir: Path, preflight_only: bool = False) -> int:
    paths = OrchestratorPaths.from_root(orchestrator_dir)
    inputs_path = paths.inputs / "lustre_inputs.csv"
    map_path = paths.inputs / "machine_ssh_map.csv"
    paths.outputs.mkdir(parents=True, exist_ok=True)
    paths.logs.mkdir(parents=True, exist_ok=True)

    values = load_inputs(inputs_path)
    machines = load_machine_map(map_path)

    logger, log_path = setup_logger(paths.logs)
    logger.info("Starting Lustre CloudLab orchestration")
    logger.info("orchestrator_dir=%s", orchestrator_dir)
    logger.info("log_file=%s", log_path)
    logger.info("preflight_only=%s", "yes" if preflight_only else "no")

    csv_orchestrator_dir = (values.get("orchestrator_dir") or "").strip()
    if not csv_orchestrator_dir:
        raise WorkflowError(
            "orchestrator_dir is required in lustre_inputs.csv actual_input column."
        )
    csv_orchestrator_resolved = Path(csv_orchestrator_dir).expanduser().resolve()
    if csv_orchestrator_resolved != orchestrator_dir:
        raise WorkflowError(
            "orchestrator_dir in lustre_inputs.csv does not match --orchestrator-dir. "
            f"csv={csv_orchestrator_resolved} cli={orchestrator_dir}"
        )

    timeout_seconds = to_int(values.get("ssh_timeout_seconds", "20"), "ssh_timeout_seconds")
    strict_host_key_checking = to_bool(values.get("strict_host_key_checking", "no"), default=False)
    machines = route_servers_via_gateway(
        machines,
        values.get("server_ssh_gateway_id", ""),
        timeout_seconds,
        strict_host_key_checking,
        logger,
    )

    servers = [m for m in machines if m.machine_type == "server"]
    clients = [m for m in machines if m.machine_type == "client"]

    if not servers:
        raise WorkflowError("No servers found in machine_ssh_map.csv")
    if not clients:
        raise WorkflowError("No clients found in machine_ssh_map.csv")

    logger.info(
        "Role model: serverX = MGS/MDS/OSS, nodeX = clients. Servers=%d Clients=%d",
        len(servers),
        len(clients),
    )

    ssh_report_csv = paths.outputs / "ssh_validation_report.csv"
    validate_ssh_access(
        machines,
        timeout_seconds,
        strict_host_key_checking,
        logger,
        ssh_report_csv,
    )

    interface_csv = paths.outputs / "interface_inventory.csv"
    interface_map = discover_interfaces(
        machines,
        timeout_seconds,
        strict_host_key_checking,
        logger,
        interface_csv,
    )

    disk_inventory_csv = paths.outputs / "disk_inventory.csv"
    disk_inventory = discover_disk_inventory(
        servers,
        timeout_seconds,
        strict_host_key_checking,
        logger,
        disk_inventory_csv,
    )

    logger.info(
        "Disk inventory is available at %s. Use it to tune partition_targets_json if needed.",
        disk_inventory_csv,
    )

    partition_plan = parse_partition_plan(values.get("partition_targets_json", ""), disk_inventory)
    partition_plan_csv = paths.outputs / "partition_plan_resolved.csv"
    write_partition_plan_csv(partition_plan_csv, partition_plan)
    logger.info("Resolved partition plan saved to: %s", partition_plan_csv)

    configured_run_partitioning = to_bool(values.get("run_partitioning", "no"), default=False)
    run_partitioning = configured_run_partitioning and not preflight_only
    reboot_after_partitioning = to_bool(values.get("reboot_after_partitioning", "yes"), default=True)
    reboot_wait_seconds = to_int(values.get("reboot_wait_seconds", "120"), "reboot_wait_seconds")

    servers_by_id = {m.machine_id: m for m in servers}
    machines_by_id = {m.machine_id: m for m in machines}

    if run_partitioning:
        apply_partitioning(
            servers_by_id,
            partition_plan,
            timeout_seconds,
            strict_host_key_checking,
            reboot_after_partitioning,
            reboot_wait_seconds,
            logger,
        )
    else:
        reason = "preflight-only safety override" if preflight_only else "run_partitioning=no"
        logger.info("Partitioning step skipped (%s)", reason)

    partition_validation_csv = paths.outputs / "partition_validation.csv"
    selected_partitions = validate_and_select_partitions(
        servers_by_id,
        partition_plan,
        timeout_seconds,
        strict_host_key_checking,
        logger,
        partition_validation_csv,
        project_blank_disks=preflight_only and configured_run_partitioning,
    )
    logger.info("Partition validation report: %s", partition_validation_csv)

    fs_name = values.get("filesystem_name", "hasanfs").strip() or "hasanfs"
    mgt_server_id = values.get("mgt_server_id", "server0").strip() or "server0"
    mdt_count = to_int(values.get("mdt_count", "1"), "mdt_count")
    ost_count = to_int(values.get("ost_count", "1"), "ost_count")

    if mgt_server_id not in servers_by_id:
        raise WorkflowError(f"mgt_server_id {mgt_server_id} is not a known server")

    mgs_nid = normalize_mgs_nid(values.get("mgs_nid_ip", "AUTO"), interface_map[mgt_server_id]["ip"])
    logger.info("Filesystem=%s MGT server=%s MGS NID=%s", fs_name, mgt_server_id, mgs_nid)

    server_ids = [m.machine_id for m in servers]
    client_ids = [m.machine_id for m in clients]

    mount_plan = build_mount_plan(server_ids, selected_partitions, mgt_server_id, mdt_count, ost_count)
    mount_plan_csv = paths.outputs / "lustre_mount_plan.csv"
    write_mount_plan_csv(mount_plan_csv, mount_plan)
    logger.info("Mount plan saved to: %s", mount_plan_csv)

    configured_execute_mount = to_bool(values.get("execute_mount", "no"), default=False)
    execute_mount = configured_execute_mount and not preflight_only
    mount_operation = normalize_mount_operation(values.get("mount_operation", "format_and_mount"))
    verify_client_lfs_df = to_bool(values.get("verify_client_lfs_df", "yes"), default=True)
    allow_degraded_ost_mounts = to_bool(
        values.get("allow_degraded_ost_mounts", "no"),
        default=False,
    )
    max_parallel_server_jobs = to_int(
        values.get("max_parallel_server_jobs", "8"),
        "max_parallel_server_jobs",
    )
    if not 1 <= max_parallel_server_jobs <= 32:
        raise WorkflowError("max_parallel_server_jobs must be between 1 and 32")
    logger.info("Maximum parallel server jobs: %d", max_parallel_server_jobs)
    client_lfs_df_report = paths.outputs / "client_lfs_df_report.txt"

    if execute_mount:
        logger.info("Mount lifecycle mode: %s", mount_operation)
        effective_mount_plan = mount_plan
        if mount_operation in {"unmount_remount", "unmount_reformat_remount"}:
            effective_mount_plan = resolve_mount_plan_from_live_mounts(
                machines_by_id,
                server_ids,
                mount_plan,
                timeout_seconds,
                strict_host_key_checking,
                logger,
            )

        if mount_operation == "format_and_mount":
            execute_mount_plan(
                machines_by_id,
                server_ids,
                client_ids,
                interface_map,
                mount_plan,
                fs_name,
                mgs_nid,
                True,
                timeout_seconds,
                strict_host_key_checking,
                verify_client_lfs_df,
                allow_degraded_ost_mounts,
                max_parallel_server_jobs,
                logger,
                client_lfs_df_report,
            )
        elif mount_operation == "unmount_remount":
            execute_unmount_plan(
                machines_by_id,
                client_ids,
                effective_mount_plan,
                fs_name,
                timeout_seconds,
                strict_host_key_checking,
                max_parallel_server_jobs,
                logger,
            )
            execute_mount_plan(
                machines_by_id,
                server_ids,
                client_ids,
                interface_map,
                effective_mount_plan,
                fs_name,
                mgs_nid,
                False,
                timeout_seconds,
                strict_host_key_checking,
                verify_client_lfs_df,
                allow_degraded_ost_mounts,
                max_parallel_server_jobs,
                logger,
                client_lfs_df_report,
            )
        elif mount_operation == "unmount_reformat_remount":
            execute_unmount_plan(
                machines_by_id,
                client_ids,
                effective_mount_plan,
                fs_name,
                timeout_seconds,
                strict_host_key_checking,
                max_parallel_server_jobs,
                logger,
            )
            execute_mount_plan(
                machines_by_id,
                server_ids,
                client_ids,
                interface_map,
                effective_mount_plan,
                fs_name,
                mgs_nid,
                True,
                timeout_seconds,
                strict_host_key_checking,
                verify_client_lfs_df,
                allow_degraded_ost_mounts,
                max_parallel_server_jobs,
                logger,
                client_lfs_df_report,
            )
        else:  # pragma: no cover - normalize_mount_operation enforces values
            raise WorkflowError(f"Unsupported mount_operation: {mount_operation}")
    else:
        logger.info("Mount step skipped (execute_mount=no). Review %s and rerun.", mount_plan_csv)

    optional_mpich = to_bool(values.get("optional_run_mpich_setup", "no"), default=False)
    optional_darshan = to_bool(values.get("optional_run_darshan_setup", "no"), default=False)
    optional_globus = to_bool(values.get("optional_run_globus_setup", "no"), default=False)
    darshan_version = (values.get("darshan_version", "3.5.0") or "3.5.0").strip()
    globus_owner_user = "mrashid2"
    if optional_globus:
        globus_owner_user = infer_globus_owner_user(machines, logger)
    optional_sw_inventory = to_bool(
        values.get("optional_generate_software_inventory", "no"),
        default=False,
    )
    sw_inventory_machine_id = (
        values.get("software_inventory_machine_id", "node0") or "node0"
    ).strip()

    if preflight_only:
        validate_optional_prerequisites(
            machines_by_id,
            clients,
            optional_mpich,
            optional_darshan,
            optional_globus,
            optional_sw_inventory,
            sw_inventory_machine_id,
            globus_owner_user,
            darshan_version,
            timeout_seconds,
            strict_host_key_checking,
            logger,
            paths.outputs / "optional_prerequisite_report.csv",
        )
        logger.info("Preflight complete. No partitioning, formatting, mounting, or setup was executed.")
        logger.info("Artifacts: %s", paths.outputs)
        logger.info("Detailed log: %s", log_path)
        return 0

    script_dir = Path(__file__).resolve().parent
    mpich_script = script_dir / "mpich_setup.sh"
    run_optional_script(
        optional_mpich,
        "MPICH setup",
        ["bash", str(mpich_script), str(map_path)],
        timeout_seconds,
        logger,
    )

    darshan_script = script_dir / "darshan_setup_clients.sh"
    run_optional_script(
        optional_darshan,
        "Darshan client setup",
        ["bash", str(darshan_script), str(map_path), fs_name, darshan_version],
        timeout_seconds,
        logger,
    )

    if optional_globus:
        node0 = machines_by_id.get("node0")
        if node0 is None:
            raise WorkflowError("Globus setup requires node0 in machine_ssh_map.csv")
        logger.info("Running optional step: Globus Connect Personal setup on node0 as remote root")
        globus_script = script_dir / "setup_globus_personal.sh"
        globus_result = run_local_script_remote_as_root(
            node0,
            globus_script,
            [globus_owner_user, fs_name],
            timeout_seconds,
            strict_host_key_checking,
            logger,
        )
        if globus_result.returncode != 0:
            raise WorkflowError(
                "Optional step failed (remote Globus setup on node0): "
                f"{globus_result.stderr or globus_result.stdout}"
            )
    else:
        logger.info("Optional step skipped: Globus Connect Personal setup on node0")

    sw_probe_script = script_dir / "software_inventory_probe.py"
    sw_probe_cmd = [
        "python3",
        str(sw_probe_script),
        "--orchestrator-dir",
        str(orchestrator_dir),
        "--machine-id",
        sw_inventory_machine_id,
        "--ssh-timeout-seconds",
        str(timeout_seconds),
    ]
    if strict_host_key_checking:
        sw_probe_cmd.append("--strict-host-key-checking")
    run_optional_script(
        optional_sw_inventory,
        "Software inventory probe",
        sw_probe_cmd,
        max(timeout_seconds, 120),
        logger,
    )

    logger.info("Workflow complete.")
    logger.info("Artifacts: %s", paths.outputs)
    logger.info("Detailed log: %s", log_path)
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lustre CloudLab CSV-driven setup orchestrator")
    sub = parser.add_subparsers(dest="command", required=True)

    init_parser = sub.add_parser("init", help="Create CSV templates in orchestrator directory")
    init_parser.add_argument(
        "--orchestrator-dir",
        required=True,
        help="Run root containing inputs/, outputs/, and logs/",
    )
    init_parser.add_argument(
        "--prefill-machine-map",
        action="store_true",
        help="Prefill machine_ssh_map.csv with generic server/client placeholder rows",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing lustre_inputs.csv and machine_ssh_map.csv",
    )

    run_parser = sub.add_parser("run", help="Execute workflow from CSV inputs")
    run_parser.add_argument(
        "--orchestrator-dir",
        required=True,
        help="Run root containing inputs/, outputs/, and logs/",
    )
    run_parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Run read-only SSH, interface, disk, partition-plan, mount-plan, and optional prerequisite validation",
    )

    return parser.parse_args()


def main() -> int:
    args = parse_args()
    orchestrator_dir = Path(args.orchestrator_dir).expanduser().resolve()
    orchestrator_dir.mkdir(parents=True, exist_ok=True)

    try:
        if args.command == "init":
            init_templates(orchestrator_dir, args.prefill_machine_map, args.force)
            print(f"Created templates in {orchestrator_dir}")
            print(f"- {orchestrator_dir / 'inputs' / 'lustre_inputs.csv'}")
            print(f"- {orchestrator_dir / 'inputs' / 'machine_ssh_map.csv'}")
            print(
                "Populate actual_input (including required orchestrator_dir), then run 'run'."
            )
            return 0

        if args.command == "run":
            return run_workflow(orchestrator_dir, preflight_only=args.preflight_only)

        raise WorkflowError(f"Unsupported command: {args.command}")
    except WorkflowError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
