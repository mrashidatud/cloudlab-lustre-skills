#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAP_FILE="${1:-${SCRIPT_DIR}/machine_ssh_map.csv}"
FS_NAME="${2:-hasanfs}"
DARSHAN_VERSION="${3:-3.5.0}"

if [[ ! -f "${MAP_FILE}" ]]; then
  echo "ERROR: CSV file not found: ${MAP_FILE}" >&2
  exit 1
fi

prepare_ssh_parts() {
  local ssh_command="$1"
  read -r -a SSH_PARTS <<< "${ssh_command}"
  if [[ "${#SSH_PARTS[@]}" -eq 0 || "${SSH_PARTS[0]}" != "ssh" ]]; then
    return 1
  fi

  SSH_PARTS=(ssh -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "${SSH_PARTS[@]:1}")
  return 0
}

run_remote_root() {
  local id="$1"
  local ssh_command="$2"
  local remote_cmd="$3"

  if ! prepare_ssh_parts "${ssh_command}"; then
    echo "[${id}] ERROR: invalid ssh_command in CSV: ${ssh_command}" >&2
    return 1
  fi

  {
    printf '%s\n' "set -euo pipefail"
    printf '%s\n' "${remote_cmd}"
  } | "${SSH_PARTS[@]}" "sudo" "-i" "bash" "-s"
}

node0_ssh_command=""
total_clients=0
failed=0
failed_nodes=()
declare -a CLIENT_IDS=()
declare -a CLIENT_SSH=()

while IFS=, read -r id ssh_command machine_type; do
  id="${id//$'\r'/}"
  ssh_command="${ssh_command//$'\r'/}"
  machine_type="${machine_type//$'\r'/}"
  if [[ "${id}" == "id" ]]; then
    continue
  fi
  if [[ "${machine_type}" != "client" ]]; then
    continue
  fi

  total_clients=$((total_clients + 1))
  CLIENT_IDS+=("${id}")
  CLIENT_SSH+=("${ssh_command}")
  if [[ "${id}" == "node0" ]]; then
    node0_ssh_command="${ssh_command}"
  fi
done < "${MAP_FILE}"

if [[ "${total_clients}" -eq 0 ]]; then
  echo "ERROR: no clients found in ${MAP_FILE}" >&2
  exit 1
fi

if [[ -z "${node0_ssh_command}" ]]; then
  echo "ERROR: node0 with machine_type=client not found in ${MAP_FILE}" >&2
  exit 1
fi

NODE0_SETUP_CMD=$(cat <<EOF
DARSHAN_ROOT="/mnt/${FS_NAME}/darshan-${DARSHAN_VERSION}"
DARSHAN_LIB="\${DARSHAN_ROOT}/darshan-runtime/install/lib/libdarshan.so"
LOG_DIR="/mnt/${FS_NAME}/darshan-logs"
MK_LOG_DIRS="\${DARSHAN_ROOT}/darshan-runtime/install/bin/darshan-mk-log-dirs.pl"
SETUP_DIR="/custom-install/scripts/io_profiler_setup_scripts"
RUNTIME_SCRIPT="\${SETUP_DIR}/darshan_runtime_setup.sh"
UTIL_SCRIPT="\${SETUP_DIR}/darshan_util_setup.sh"

if [[ ! -d "\${SETUP_DIR}" ]]; then
  echo "ERROR: setup directory missing: \${SETUP_DIR}" >&2
  exit 1
fi
if [[ ! -f "\${RUNTIME_SCRIPT}" || ! -f "\${UTIL_SCRIPT}" ]]; then
  echo "ERROR: required setup scripts are missing in \${SETUP_DIR}" >&2
  exit 1
fi

DARSHAN_SOURCE_DIR="darshan-${DARSHAN_VERSION}"

# Retarget the image-provided setup scripts. A Git clone is required because
# APMPI is a submodule and is not included in release tarballs.
sed -Ei 's|^DARSHAN_VERSION=.*|DARSHAN_VERSION="darshan-${DARSHAN_VERSION}"|' \
  "\${RUNTIME_SCRIPT}" "\${UTIL_SCRIPT}"
sed -Ei 's|^wget .*|if [[ ! -d "darshan-${DARSHAN_VERSION}/.git" ]]; then git clone --branch "${DARSHAN_VERSION}" --depth 1 --recurse-submodules --shallow-submodules https://github.com/darshan-hpc/darshan.git "darshan-${DARSHAN_VERSION}"; fi|' \
  "\${RUNTIME_SCRIPT}"
sed -i '/^tar -xvzf /d' "\${RUNTIME_SCRIPT}"

if ! grep -q 'DARSHAN_VERSION="darshan-${DARSHAN_VERSION}"' "\${RUNTIME_SCRIPT}" "\${UTIL_SCRIPT}"; then
  echo "ERROR: failed to retarget Darshan setup scripts to ${DARSHAN_VERSION}." >&2
  exit 1
fi

# Dynamically ensure darshan_util_setup.sh configures with bzlib support.
if ! grep -q -- "--with-bzlib=/usr" "\${UTIL_SCRIPT}"; then
  sed -i '/--enable-pydarshan/a\\    --with-bzlib=/usr' "\${UTIL_SCRIPT}"
fi

if [[ -f "\${DARSHAN_LIB}" ]]; then
  echo "Darshan library already exists at \${DARSHAN_LIB}; skipping runtime/util setup."
else
  cd "\${SETUP_DIR}"
  DARSHAN_VERSION="${DARSHAN_VERSION}" bash "\${RUNTIME_SCRIPT}"
  DARSHAN_VERSION="${DARSHAN_VERSION}" bash "\${UTIL_SCRIPT}"
fi

if [[ ! -f "\${DARSHAN_LIB}" ]]; then
  echo "ERROR: expected Darshan library not found after setup: \${DARSHAN_LIB}" >&2
  exit 1
fi

if [[ ! -d "\${LOG_DIR}" ]]; then
  mkdir -p "\${LOG_DIR}"
fi

if [[ -x "\${MK_LOG_DIRS}" ]]; then
  "\${MK_LOG_DIRS}"
else
  echo "WARNING: darshan-mk-log-dirs.pl not executable at \${MK_LOG_DIRS}" >&2
fi
EOF
)

echo "[node0] running Darshan setup/checks for version ${DARSHAN_VERSION} on /mnt/${FS_NAME}..."
if run_remote_root "node0" "${node0_ssh_command}" "${NODE0_SETUP_CMD}"; then
  echo "[node0] setup/checks completed successfully."
else
  echo "[node0] setup/checks FAILED." >&2
  failed=$((failed + 1))
  failed_nodes+=("node0")
fi

BASHRC_UPDATE_CMD=$(cat <<EOF
if [[ -f /root/.bashrc ]]; then
  sed -Ei 's/3\\.[0-9]+\\.[0-9]+/${DARSHAN_VERSION}/g' /root/.bashrc
  grep -q '${DARSHAN_VERSION}' /root/.bashrc || echo '# darshan version ${DARSHAN_VERSION}' >> /root/.bashrc
else
  echo '/root/.bashrc not found; skipping.'
fi
EOF
)

for idx in "${!CLIENT_IDS[@]}"; do
  id="${CLIENT_IDS[$idx]}"
  ssh_cmd="${CLIENT_SSH[$idx]}"

  echo "[${id}] updating /root/.bashrc Darshan version to ${DARSHAN_VERSION}..."
  if run_remote_root "${id}" "${ssh_cmd}" "${BASHRC_UPDATE_CMD}"; then
    echo "[${id}] /root/.bashrc update completed."
  else
    echo "[${id}] /root/.bashrc update FAILED." >&2
    failed=$((failed + 1))
    failed_nodes+=("${id}")
  fi
done

echo
echo "Summary: total_clients=${total_clients}, failed=${failed}, version=${DARSHAN_VERSION}, fs=/mnt/${FS_NAME}"
if [[ "${failed}" -gt 0 ]]; then
  echo "Failed nodes: ${failed_nodes[*]}" >&2
  exit 1
fi
