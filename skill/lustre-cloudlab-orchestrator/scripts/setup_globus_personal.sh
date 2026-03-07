#!/usr/bin/env bash
set -euo pipefail

# Globus Connect Personal setup script
#
# What this script does:
# 1) Installs/updates Globus Connect Personal under:
#      /custom-install/software/globus-connect-personal
# 2) Creates a stable symlink:
#      /custom-install/software/globus-connect-personal/current
# 3) Creates wrapper commands in:
#      /custom-install/software/globus-connect-personal/bin
# 4) Uses config directory:
#      /custom-install/software/globus-connect-personal/config
# 5) Sets ownership to the chosen endpoint user
#
# Usage:
#   bash setup_globus_personal.sh [owner_user] [filesystem_name]
#
# Example:
#   bash setup_globus_personal.sh
#   bash setup_globus_personal.sh alice scratchfs
#
# Environment variable overrides:
#   OWNER_USER, FS_NAME, BASE_DIR, DOWNLOAD_URL, ENDPOINT_NAME,
#   ENDPOINT_DESCRIPTION, RESTRICT_PATHS
#
# Start/Stop/Status (as endpoint user):
#   /custom-install/software/globus-connect-personal/bin/gcp-start &
#   /custom-install/software/globus-connect-personal/bin/gcp-stop
#   /custom-install/software/globus-connect-personal/bin/gcp-status
#
# Optional: start with explicit transfer path restriction:
#   /custom-install/software/globus-connect-personal/bin/gcp-start \
#     -restrict-paths "rw/mnt/<filesystem_name>" &

OWNER_USER="${1:-${OWNER_USER:-mrashid2}}"
FS_NAME="${2:-${FS_NAME:-hasanfs}}"
BASE_DIR="${BASE_DIR:-/custom-install/software/globus-connect-personal}"
DOWNLOAD_URL="${DOWNLOAD_URL:-https://downloads.globus.org/globus-connect-personal/linux/stable/globusconnectpersonal-latest.tgz}"
ENDPOINT_NAME="${ENDPOINT_NAME:-${OWNER_USER}-cluster}"
ENDPOINT_DESCRIPTION="${ENDPOINT_DESCRIPTION:-CloudLab cluster endpoint}"
RESTRICT_PATHS="${RESTRICT_PATHS:-rw/mnt/${FS_NAME}}"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: run as root (script needs to write under /custom-install and set ownership)." >&2
  exit 1
fi

if ! id "${OWNER_USER}" >/dev/null 2>&1; then
  echo "ERROR: user '${OWNER_USER}' does not exist." >&2
  exit 1
fi

OWNER_GROUP="$(id -gn "${OWNER_USER}")"

echo "[1/6] Preparing install directories..."
mkdir -p "${BASE_DIR}" "${BASE_DIR}/bin" "${BASE_DIR}/config"

echo "[2/6] Downloading Globus Connect Personal tarball..."
cd "${BASE_DIR}"
wget -q -O globusconnectpersonal-latest.tgz "${DOWNLOAD_URL}"

echo "[3/6] Extracting package..."
tmp_extract_dir="$(mktemp -d "${BASE_DIR}/.extract.XXXXXX")"
tar xzf globusconnectpersonal-latest.tgz -C "${tmp_extract_dir}"
new_dir="$(find "${tmp_extract_dir}" -maxdepth 1 -type d -name 'globusconnectpersonal-[0-9]*' | head -n1)"
if [[ -z "${new_dir}" ]]; then
  echo "ERROR: extracted package directory not found." >&2
  rm -rf "${tmp_extract_dir}"
  exit 1
fi
version_dir_name="$(basename "${new_dir}")"
if [[ ! -d "${BASE_DIR}/${version_dir_name}" ]]; then
  mv "${new_dir}" "${BASE_DIR}/${version_dir_name}"
else
  rm -rf "${new_dir}"
fi
rm -rf "${tmp_extract_dir}"

latest_installed="$(find "${BASE_DIR}" -maxdepth 1 -type d -name 'globusconnectpersonal-[0-9]*' | sort -V | tail -n1)"
if [[ -z "${latest_installed}" ]]; then
  echo "ERROR: no installed version directory found after extraction." >&2
  exit 1
fi

echo "[4/6] Updating 'current' symlink -> ${latest_installed}"
ln -sfn "${latest_installed}" "${BASE_DIR}/current"

echo "[5/6] Writing wrapper scripts..."
cat > "${BASE_DIR}/bin/gcp" <<WRAP
#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE_DIR}"
REAL_DIR="\$(readlink -f "\$BASE/current")"
cd "\$REAL_DIR"
if [[ "\${1:-}" == "-version" || "\${1:-}" == "-h" || "\${1:-}" == "--help" ]]; then
  exec "./globusconnectpersonal" "\$@"
fi
exec "./globusconnectpersonal" -dir "\$BASE/config" "\$@"
WRAP

cat > "${BASE_DIR}/bin/gcp-setup" <<WRAP
#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE_DIR}"
REAL_DIR="\$(readlink -f "\$BASE/current")"
if [[ \$# -eq 0 ]]; then
  echo "Usage: \$0 --name '<endpoint-name>' --description '<description>' [other -setup args]" >&2
  echo "Example: \$0 --name '${ENDPOINT_NAME}' --description '${ENDPOINT_DESCRIPTION}'" >&2
  exit 1
fi
cd "\$REAL_DIR"
exec "./globusconnectpersonal" -dir "\$BASE/config" -setup "\$@"
WRAP

cat > "${BASE_DIR}/bin/gcp-start" <<WRAP
#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE_DIR}"
REAL_DIR="\$(readlink -f "\$BASE/current")"
cd "\$REAL_DIR"
exec "./globusconnectpersonal" -dir "\$BASE/config" -start "\$@"
WRAP

cat > "${BASE_DIR}/bin/gcp-stop" <<WRAP
#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE_DIR}"
REAL_DIR="\$(readlink -f "\$BASE/current")"
cd "\$REAL_DIR"
exec "./globusconnectpersonal" -dir "\$BASE/config" -stop "\$@"
WRAP

cat > "${BASE_DIR}/bin/gcp-status" <<WRAP
#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE_DIR}"
REAL_DIR="\$(readlink -f "\$BASE/current")"
cd "\$REAL_DIR"
exec "./globusconnectpersonal" -dir "\$BASE/config" -status "\$@"
WRAP

chmod +x "${BASE_DIR}/bin/gcp" "${BASE_DIR}/bin/gcp-setup" "${BASE_DIR}/bin/gcp-start" "${BASE_DIR}/bin/gcp-stop" "${BASE_DIR}/bin/gcp-status"

echo "[6/6] Setting ownership and final checks..."
chown -R "${OWNER_USER}:${OWNER_GROUP}" "${BASE_DIR}"

su - "${OWNER_USER}" -s /bin/bash -c "${BASE_DIR}/bin/gcp -version"

echo
echo "Install complete."
echo "Base: ${BASE_DIR}"
echo "Wrappers: ${BASE_DIR}/bin/gcp-{setup,start,stop,status}"
echo "Suggested endpoint registration command (as ${OWNER_USER}):"
echo "  ${BASE_DIR}/bin/gcp-setup --name \"${ENDPOINT_NAME}\" --description \"${ENDPOINT_DESCRIPTION}\""
echo "Optional restricted start path:"
echo "  ${BASE_DIR}/bin/gcp-start -restrict-paths \"${RESTRICT_PATHS}\" &"
