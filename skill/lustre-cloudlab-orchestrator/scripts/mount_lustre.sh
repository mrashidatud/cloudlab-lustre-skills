#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SCRIPT="${SCRIPT_DIR}/lustre_cloudlab_setup.py"

if [[ "${#}" -lt 1 ]]; then
  echo "Usage: $0 <orchestrator_dir>" >&2
  echo "ERROR: orchestrator_dir is required." >&2
  exit 1
fi
ORCHESTRATOR_DIR="${1}"

if [[ ! -f "${SKILL_SCRIPT}" ]]; then
  echo "ERROR: skill runner not found: ${SKILL_SCRIPT}" >&2
  exit 1
fi

if [[ ! -f "${ORCHESTRATOR_DIR}/inputs/lustre_inputs.csv" || ! -f "${ORCHESTRATOR_DIR}/inputs/machine_ssh_map.csv" ]]; then
  echo "Initializing CSV templates in ${ORCHESTRATOR_DIR}"
  python3 "${SKILL_SCRIPT}" init --orchestrator-dir "${ORCHESTRATOR_DIR}" --prefill-machine-map
  echo "Populate ${ORCHESTRATOR_DIR}/inputs/lustre_inputs.csv (actual_input, including required orchestrator_dir) then rerun."
  exit 0
fi

python3 "${SKILL_SCRIPT}" run --orchestrator-dir "${ORCHESTRATOR_DIR}"
