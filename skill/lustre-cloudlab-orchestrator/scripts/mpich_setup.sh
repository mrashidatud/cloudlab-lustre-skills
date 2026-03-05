#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAP_FILE="${1:-${SCRIPT_DIR}/machine_ssh_map.csv}"

if [[ ! -f "${MAP_FILE}" ]]; then
  echo "ERROR: CSV file not found: ${MAP_FILE}" >&2
  exit 1
fi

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
  CLIENT_IDS+=("${id}")
  CLIENT_SSH+=("${ssh_command}")
done < "${MAP_FILE}"

TOTAL_CLIENTS="${#CLIENT_IDS[@]}"
if [[ "${TOTAL_CLIENTS}" -eq 0 ]]; then
  echo "ERROR: no client rows found in ${MAP_FILE}" >&2
  exit 1
fi

prepare_ssh_parts() {
  local ssh_command="$1"
  read -r -a SSH_PARTS <<< "${ssh_command}"
  if [[ "${#SSH_PARTS[@]}" -eq 0 || "${SSH_PARTS[0]}" != "ssh" ]]; then
    return 1
  fi

  local has_tty=0
  local token
  for token in "${SSH_PARTS[@]}"; do
    if [[ "${token}" == "-t" || "${token}" == "-tt" ]]; then
      has_tty=1
      break
    fi
  done
  if [[ "${has_tty}" -eq 0 ]]; then
    SSH_PARTS=(ssh -tt "${SSH_PARTS[@]:1}")
  fi

  SSH_PARTS=(ssh -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "${SSH_PARTS[@]:1}")
  return 0
}

extract_ssh_target() {
  local ssh_command="$1"
  local parts
  read -r -a parts <<< "${ssh_command}"
  if [[ "${#parts[@]}" -eq 0 || "${parts[0]}" != "ssh" ]]; then
    return 1
  fi
  printf "%s\n" "${parts[$((${#parts[@]} - 1))]}"
}

run_remote_root() {
  local id="$1"
  local ssh_command="$2"
  local remote_cmd="$3"

  if ! prepare_ssh_parts "${ssh_command}"; then
    echo "[${id}] ERROR: invalid ssh_command: ${ssh_command}" >&2
    return 1
  fi

  "${SSH_PARTS[@]}" -n "sudo -i bash -lc $(printf '%q' "set -euo pipefail; ${remote_cmd}")"
}

scp_to_remote() {
  local id="$1"
  local ssh_command="$2"
  local src="$3"
  local dst="$4"
  local target

  if ! target="$(extract_ssh_target "${ssh_command}")"; then
    echo "[${id}] ERROR: invalid ssh_command for scp: ${ssh_command}" >&2
    return 1
  fi

  scp -q -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "${src}" "${target}:${dst}"
}

scp_from_remote() {
  local id="$1"
  local ssh_command="$2"
  local src="$3"
  local dst="$4"
  local target

  if ! target="$(extract_ssh_target "${ssh_command}")"; then
    echo "[${id}] ERROR: invalid ssh_command for scp: ${ssh_command}" >&2
    return 1
  fi

  scp -q -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "${target}:${src}" "${dst}"
}

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT
ALL_KEYS="${TMP_DIR}/all_keys.txt"
: > "${ALL_KEYS}"

for idx in "${!CLIENT_IDS[@]}"; do
  id="${CLIENT_IDS[$idx]}"
  ssh_cmd="${CLIENT_SSH[$idx]}"

  echo "[${id}] collecting root public key"
  run_remote_root "${id}" "${ssh_cmd}" "mkdir -p /root/.ssh /root/keys; chmod 700 /root/.ssh /root/keys; if [[ ! -f /root/.ssh/id_rsa.pub ]]; then ssh-keygen -q -t rsa -N '' -f /root/.ssh/id_rsa; fi; cat /root/.ssh/id_rsa.pub > /root/keys/pub_key.txt"
  pub_key="$(run_remote_root "${id}" "${ssh_cmd}" "cat /root/keys/pub_key.txt")"
  printf "%s\n" "${pub_key}" >> "${ALL_KEYS}"
done

HFILE_CONTENT_FILE="${TMP_DIR}/hfile"
for id in "${CLIENT_IDS[@]}"; do
  printf "%s\n" "${id}" >> "${HFILE_CONTENT_FILE}"
done

ALL_KEYS_B64="$(base64 < "${ALL_KEYS}" | tr -d '\n')"
HFILE_B64="$(base64 < "${HFILE_CONTENT_FILE}" | tr -d '\n')"

for idx in "${!CLIENT_IDS[@]}"; do
  id="${CLIENT_IDS[$idx]}"
  ssh_cmd="${CLIENT_SSH[$idx]}"

  echo "[${id}] distributing authorized keys and SSH config"
  run_remote_root "${id}" "${ssh_cmd}" "mkdir -p /root/keys"
  run_remote_root "${id}" "${ssh_cmd}" "echo '${ALL_KEYS_B64}' | base64 -d > /root/keys/all_keys.txt"
  run_remote_root "${id}" "${ssh_cmd}" "cat /root/keys/all_keys.txt >> /root/.ssh/authorized_keys; rm -rf /root/keys; touch /root/.ssh/config; grep -q 'StrictHostKeyChecking no' /root/.ssh/config || printf 'Host *\nStrictHostKeyChecking no\nUserKnownHostsFile /dev/null\n' >> /root/.ssh/config; chmod 600 /root/.ssh/config"
  run_remote_root "${id}" "${ssh_cmd}" "echo '${HFILE_B64}' | base64 -d > /root/hfile; chmod 600 /root/hfile"
done

for idx in "${!CLIENT_IDS[@]}"; do
  id="${CLIENT_IDS[$idx]}"
  ssh_cmd="${CLIENT_SSH[$idx]}"

  echo "[${id}] validating MPICH hostfile (/root/hfile) with ${TOTAL_CLIENTS} clients"
  run_remote_root "${id}" "${ssh_cmd}" "mpiexec -f /root/hfile -np ${TOTAL_CLIENTS} hostname"
done

echo "MPICH setup complete for ${TOTAL_CLIENTS} client(s)."
