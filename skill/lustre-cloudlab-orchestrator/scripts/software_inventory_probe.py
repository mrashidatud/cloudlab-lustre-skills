#!/usr/bin/env python3
"""Probe software setup on a CloudLab machine and write durable inventory artifacts."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import logging
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

MACHINE_COLUMNS = ["id", "ssh_command", "machine_type"]

BINARIES = [
    "python3",
    "pip3",
    "gcc",
    "g++",
    "gfortran",
    "cmake",
    "spack",
    "conda",
    "mpicc",
    "mpiexec",
    "h5pcc",
    "h5cc",
    "adios2-config",
    "nf-config",
    "sbatch",
    "srun",
]

ENV_KEYS = [
    "PATH",
    "LD_LIBRARY_PATH",
    "PYTHONPATH",
    "SPACK_ROOT",
    "CONDA_PREFIX",
    "HDF5_DIR",
    "ADIOS2_DIR",
]

EXPECTED_PATHS = [
    ("benchmarks", "dlio_benchmark", "/custom-install/benchmarks/dlio_benchmark"),
    ("benchmarks", "filebench", "/custom-install/benchmarks/filebench"),
    ("benchmarks", "h5bench", "/custom-install/benchmarks/h5bench"),
    ("benchmarks", "io500", "/custom-install/benchmarks/io500"),
    ("hpc-tools", "ADIOS2", "/custom-install/hpc-tools/ADIOS2"),
    ("hpc-tools", "hdf5-1.14.4-3", "/custom-install/hpc-tools/hdf5-1.14.4-3"),
    ("hpc-tools", "pnetcdf-1.13.0", "/custom-install/hpc-tools/pnetcdf-1.13.0"),
    ("hpc-tools", "vol-async", "/custom-install/hpc-tools/vol-async"),
    ("hpc-tools", "mpich-4.3.0", "/custom-install/hpc-tools/mpich-4.3.0"),
    ("io-profilers", "darshan-3.4.5 source", "/custom-install/io-profilers/darshan-3.4.5"),
    ("io-profilers", "darshan-3.4.6 source", "/custom-install/io-profilers/darshan-3.4.6"),
    ("io-profilers", "dxt-explorer", "/custom-install/io-profilers/dxt-explorer"),
    ("package-managers", "miniconda3", "/custom-install/package-managers/miniconda3"),
    ("package-managers", "spack", "/custom-install/package-managers/spack"),
    ("scheduler", "slurm-24.05.3 source", "/custom-install/scheduler/slurm-24.05.3"),
    ("scripts", "setup scripts root", "/custom-install/scripts"),
]


class ProbeError(RuntimeError):
    pass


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
        raise ProbeError(f"Command timed out after {timeout}s: {cmd_display}") from exc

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
        raise ProbeError(f"Invalid ssh command: {ssh_command}")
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


def setup_logger(orchestrator_dir: Path, machine_id: str) -> Tuple[logging.Logger, Path]:
    log_dir = orchestrator_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = log_dir / f"software_probe_{machine_id}_{ts}.log"

    logger = logging.getLogger(f"software_probe_{machine_id}_{ts}")
    logger.setLevel(logging.DEBUG)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(logging.INFO)
    stream_handler.setFormatter(logging.Formatter("%(message)s"))

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger, log_path


def load_machine_map(map_path: Path) -> Dict[str, Machine]:
    if not map_path.exists():
        raise ProbeError(f"Machine map CSV not found: {map_path}")

    machines: Dict[str, Machine] = {}
    with map_path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != MACHINE_COLUMNS:
            raise ProbeError(
                f"Invalid machine_ssh_map.csv header. Expected {MACHINE_COLUMNS}, got {reader.fieldnames}"
            )
        for row in reader:
            machine_id = (row.get("id") or "").strip()
            ssh_command = (row.get("ssh_command") or "").strip()
            machine_type = (row.get("machine_type") or "").strip().lower()
            if not machine_id:
                continue
            machines[machine_id] = Machine(machine_id, ssh_command, machine_type)
    if not machines:
        raise ProbeError("machine_ssh_map.csv is empty")
    return machines


def load_input_value(orchestrator_dir: Path, input_key: str, fallback: str) -> str:
    inputs_path = orchestrator_dir / "inputs" / "lustre_inputs.csv"
    if not inputs_path.exists():
        return fallback

    with inputs_path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            key = (row.get("input_key") or "").strip()
            if key != input_key:
                continue
            actual_val = (row.get("actual_input") or "").strip()
            default_val = (row.get("default_value") or "").strip()
            return actual_val or default_val or fallback
    return fallback


def parse_key_value_lines(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def probe_host_info(
    machine: Machine,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> Dict[str, str]:
    cmd = (
        'echo "hostname=$(hostname -f)"; '
        'echo "kernel=$(uname -r)"; '
        'if [ -f /etc/redhat-release ]; then echo "os=$(cat /etc/redhat-release)"; fi; '
        'lv=$(modinfo lustre 2>/dev/null | awk \'/^version:/{print $2; exit}\'); '
        'echo "lustre_module_version=${lv:-unknown}"'
    )
    result = run_remote_as_root(machine, cmd, timeout_seconds, strict_host_key_checking, logger)
    if result.returncode != 0:
        raise ProbeError(f"Failed host probe: {result.stderr or result.stdout}")
    return parse_key_value_lines(result.stdout)


def probe_top_level_layout(
    machine: Machine,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> List[str]:
    cmd = "if [ -d /custom-install ]; then find /custom-install -mindepth 1 -maxdepth 1 -type d -printf '%f\\n' | sort; fi"
    result = run_remote_as_root(machine, cmd, timeout_seconds, strict_host_key_checking, logger)
    if result.returncode != 0:
        raise ProbeError(f"Failed /custom-install layout probe: {result.stderr or result.stdout}")
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def probe_expected_paths(
    machine: Machine,
    fs_name: str,
    darshan_version: str,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    checks = list(EXPECTED_PATHS)
    checks.append(
        (
            "io-profilers",
            "darshan-runtime current",
            f"/mnt/{fs_name}/darshan-{darshan_version}/darshan-runtime/install/lib/libdarshan.so",
        )
    )
    checks.append(
        (
            "io-profilers",
            "darshan-util current",
            f"/mnt/{fs_name}/darshan-{darshan_version}/darshan-util/install/bin/darshan-parser",
        )
    )

    for category, item, path in checks:
        cmd = (
            f"P={shlex.quote(path)}; "
            'if [ -d "$P" ]; then echo present\\|dir; '
            'elif [ -f "$P" ]; then echo present\\|file; '
            'elif [ -L "$P" ]; then echo present\\|symlink; '
            "else echo missing\\|none; fi"
        )
        result = run_remote_as_root(machine, cmd, timeout_seconds, strict_host_key_checking, logger)
        if result.returncode != 0:
            status = "error"
            kind = "none"
            notes = result.stderr or result.stdout
        else:
            parts = (result.stdout or "missing|none").strip().split("|", 1)
            status = parts[0].strip()
            kind = parts[1].strip() if len(parts) > 1 else "none"
            notes = ""

        rows.append(
            {
                "section": "path",
                "category": category,
                "item": item,
                "status": status,
                "path_or_value": path,
                "detail": kind if not notes else notes,
            }
        )
    return rows


def probe_binaries(
    machine: Machine,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> List[Dict[str, str]]:
    quoted_bins = " ".join(shlex.quote(x) for x in BINARIES)
    cmd = (
        "for b in "
        + quoted_bins
        + "; do "
        'if command -v "$b" >/dev/null 2>&1; then '
        'p=$(command -v "$b"); '
        'v=$("$b" --version 2>/dev/null | head -n 1 || true); '
        'if [ -z "$v" ]; then v=$("$b" -V 2>/dev/null | head -n 1 || true); fi; '
        'if [ -z "$v" ]; then v=$("$b" -v 2>/dev/null | head -n 1 || true); fi; '
        'v=${v//|/ }; '
        'echo "$b|present|$p|$v"; '
        "else "
        'echo "$b|missing||"; '
        "fi; "
        "done"
    )
    result = run_remote_as_root(machine, cmd, timeout_seconds, strict_host_key_checking, logger)
    if result.returncode != 0:
        raise ProbeError(f"Binary probe failed: {result.stderr or result.stdout}")

    rows: List[Dict[str, str]] = []
    for line in result.stdout.splitlines():
        parts = line.split("|")
        if len(parts) < 4:
            continue
        name, status, path, version = [p.strip() for p in parts[:4]]
        rows.append(
            {
                "section": "binary",
                "category": "cli",
                "item": name,
                "status": status,
                "path_or_value": path,
                "detail": version,
            }
        )
    return rows


def probe_env(
    machine: Machine,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> List[Dict[str, str]]:
    quoted_keys = " ".join(shlex.quote(x) for x in ENV_KEYS)
    cmd = (
        "for k in "
        + quoted_keys
        + "; do "
        'v=$(printenv "$k" || true); '
        'if [ -n "$v" ]; then echo "$k|set|$v"; else echo "$k|unset|"; fi; '
        "done"
    )
    result = run_remote_as_root(machine, cmd, timeout_seconds, strict_host_key_checking, logger)
    if result.returncode != 0:
        raise ProbeError(f"Environment probe failed: {result.stderr or result.stdout}")

    rows: List[Dict[str, str]] = []
    for line in result.stdout.splitlines():
        parts = line.split("|", 2)
        if len(parts) < 3:
            continue
        key, status, value = [p.strip() for p in parts]
        rows.append(
            {
                "section": "env",
                "category": "environment",
                "item": key,
                "status": status,
                "path_or_value": value,
                "detail": "",
            }
        )
    return rows


def probe_setup_scripts(
    machine: Machine,
    timeout_seconds: int,
    strict_host_key_checking: bool,
    logger: logging.Logger,
) -> List[Dict[str, str]]:
    cmd = "find /custom-install/scripts -maxdepth 3 -type f 2>/dev/null | sort || true"
    result = run_remote_as_root(machine, cmd, timeout_seconds, strict_host_key_checking, logger)
    if result.returncode != 0:
        raise ProbeError(f"Setup script probe failed: {result.stderr or result.stdout}")

    rows: List[Dict[str, str]] = []
    for script_path in [line.strip() for line in result.stdout.splitlines() if line.strip()]:
        rows.append(
            {
                "section": "setup-script",
                "category": "scripts",
                "item": Path(script_path).name,
                "status": "present",
                "path_or_value": script_path,
                "detail": "",
            }
        )
    return rows


def write_inventory_csv(path: Path, rows: List[Dict[str, str]]) -> None:
    columns = ["section", "category", "item", "status", "path_or_value", "detail"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})


def write_inventory_markdown(
    path: Path,
    machine_id: str,
    host_info: Dict[str, str],
    top_dirs: List[str],
    rows: List[Dict[str, str]],
    log_path: Path,
) -> None:
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S %Z")
    lines: List[str] = []
    lines.append(f"# Software Inventory Probe ({machine_id})")
    lines.append("")
    lines.append(f"- Probe timestamp: {now}")
    lines.append(f"- Hostname: {host_info.get('hostname', '')}")
    lines.append(f"- OS: {host_info.get('os', '')}")
    lines.append(f"- Kernel: {host_info.get('kernel', '')}")
    lines.append(f"- Lustre module version: {host_info.get('lustre_module_version', '')}")
    lines.append(f"- Probe log: `{log_path}`")
    lines.append("")
    lines.append("## /custom-install Top-Level Layout")
    lines.append("")
    for name in top_dirs:
        lines.append(f"- `{name}`")
    if not top_dirs:
        lines.append("- (not found)")
    lines.append("")

    def add_table(section: str, title: str) -> None:
        section_rows = [r for r in rows if r["section"] == section]
        lines.append(f"## {title}")
        lines.append("")
        lines.append("| Category | Item | Status | Path/Value | Detail |")
        lines.append("| --- | --- | --- | --- | --- |")
        for row in section_rows:
            pv = (row.get("path_or_value", "") or "").replace("|", "\\|")
            detail = (row.get("detail", "") or "").replace("|", "\\|")
            lines.append(
                f"| {row.get('category','')} | {row.get('item','')} | {row.get('status','')} | `{pv}` | {detail} |"
            )
        if not section_rows:
            lines.append("| - | - | - | - | - |")
        lines.append("")

    add_table("path", "Expected Paths (Draft-Aligned + Current Runtime)")
    add_table("binary", "Binary Availability")
    add_table("env", "Environment Variables")
    add_table("setup-script", "Setup Scripts")

    notes: List[str] = []
    path_rows = [r for r in rows if r["section"] == "path"]
    darshan_runtime_missing = next(
        (
            r
            for r in path_rows
            if r["item"] == "darshan-runtime current" and r["status"] != "present"
        ),
        None,
    )
    darshan_runtime = next(
        (r for r in path_rows if r["item"] == "darshan-runtime current" and r["status"] == "present"),
        None,
    )
    darshan_345 = next(
        (r for r in path_rows if r["item"] == "darshan-3.4.5 source" and r["status"] == "present"),
        None,
    )
    if darshan_runtime and darshan_345:
        notes.append(
            "Darshan source 3.4.5 exists in `/custom-install/io-profilers`, while the active runtime is under the shared filesystem."
        )
    if darshan_runtime_missing:
        notes.append(
            f"Darshan runtime at `{darshan_runtime_missing['path_or_value']}` is missing on this probe target; rerun Darshan setup if profiling tools are expected."
        )

    missing_bins = [r["item"] for r in rows if r["section"] == "binary" and r["status"] != "present"]
    if missing_bins:
        notes.append("Missing binaries in active environment: " + ", ".join(sorted(missing_bins)))

    if notes:
        lines.append("## Notes")
        lines.append("")
        for note in notes:
            lines.append(f"- {note}")
        lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Probe software stack from one CloudLab machine")
    parser.add_argument(
        "--orchestrator-dir",
        required=True,
        help="Run root containing inputs/, outputs/, and logs/",
    )
    parser.add_argument(
        "--machine-id",
        default="node0",
        help="Machine ID in machine_ssh_map.csv to probe (default: node0)",
    )
    parser.add_argument(
        "--ssh-timeout-seconds",
        type=int,
        default=60,
        help="SSH timeout in seconds (default: 60)",
    )
    parser.add_argument(
        "--strict-host-key-checking",
        action="store_true",
        help="Enable strict host key checking (default: disabled)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    orchestrator_dir = Path(args.orchestrator_dir).expanduser().resolve()
    map_path = orchestrator_dir / "inputs" / "machine_ssh_map.csv"
    output_dir = orchestrator_dir / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        machines = load_machine_map(map_path)
        if args.machine_id not in machines:
            raise ProbeError(
                f"machine_id {args.machine_id} not found in {map_path}. "
                f"Available: {', '.join(sorted(machines.keys()))}"
            )
        machine = machines[args.machine_id]
        fs_name = load_input_value(orchestrator_dir, "filesystem_name", "hasanfs")
        darshan_version = load_input_value(orchestrator_dir, "darshan_version", "3.5.0")
        logger, log_path = setup_logger(orchestrator_dir, machine.machine_id)

        logger.info("Starting software probe for machine_id=%s", machine.machine_id)
        logger.info("orchestrator_dir=%s", orchestrator_dir)
        logger.info("filesystem_name=%s", fs_name)
        logger.info("darshan_version=%s", darshan_version)

        host_info = probe_host_info(
            machine,
            args.ssh_timeout_seconds,
            args.strict_host_key_checking,
            logger,
        )
        top_dirs = probe_top_level_layout(
            machine,
            args.ssh_timeout_seconds,
            args.strict_host_key_checking,
            logger,
        )
        rows: List[Dict[str, str]] = []
        rows.extend(
            probe_expected_paths(
                machine,
                fs_name,
                darshan_version,
                args.ssh_timeout_seconds,
                args.strict_host_key_checking,
                logger,
            )
        )
        rows.extend(
            probe_binaries(
                machine,
                args.ssh_timeout_seconds,
                args.strict_host_key_checking,
                logger,
            )
        )
        rows.extend(
            probe_env(
                machine,
                args.ssh_timeout_seconds,
                args.strict_host_key_checking,
                logger,
            )
        )
        rows.extend(
            probe_setup_scripts(
                machine,
                args.ssh_timeout_seconds,
                args.strict_host_key_checking,
                logger,
            )
        )

        csv_path = output_dir / f"software_inventory_{machine.machine_id}.csv"
        md_path = output_dir / f"software_inventory_{machine.machine_id}.md"
        write_inventory_csv(csv_path, rows)
        write_inventory_markdown(md_path, machine.machine_id, host_info, top_dirs, rows, log_path)

        logger.info("Wrote: %s", csv_path)
        logger.info("Wrote: %s", md_path)
        logger.info("Probe log: %s", log_path)
        return 0
    except ProbeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
