#!/bin/bash
# Use the existing Node when possible. Never source a shell profile or a version manager.
set -eu
script_dir=$(cd -- "$(/usr/bin/dirname "$0")" && pwd -P)
if [[ $(/usr/bin/uname -s) != Darwin ]] ||
   [[ $(/usr/bin/uname -m) != arm64 && $(/usr/sbin/sysctl -in sysctl.proc_translated) != 1 ]]; then
  echo "GAM requires an Apple Silicon Mac." >&2
  exit 1
fi

while IFS= read -r candidate; do
  [[ "$candidate" == /* ]] || continue
  if "$candidate" -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 18 && typeof fetch === "function" ? 0 : 1)' >/dev/null 2>&1; then
    exec "$candidate" "$script_dir/install.mjs" "$@"
  fi
done < <(type -aP node 2>/dev/null || true)

version=v24.24.0
package="node-$version-darwin-arm64"
expected=a729e07b7a04780eaf657544ab0a6d6c25a64a06f835cbc4caf50d9fe4126e14
work=''
child=''
cleanup() {
  local result=$?
  trap - EXIT
  trap '' HUP INT TERM
  if [[ -n "$child" ]]; then
    kill -TERM "$child" 2>/dev/null || true
    wait "$child" 2>/dev/null || true
  fi
  if [[ -n "$work" ]] && ! /bin/rm -rf -- "$work"; then
    echo "Could not remove temporary Node directory: $work" >&2
    exit 1
  fi
  exit "$result"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

# Waiting on a child lets the shell clean up even when it alone receives SIGTERM.
run_child() {
  local result=0
  "$@" &
  child=$!
  wait "$child" || result=$?
  child=''
  return "$result"
}

work=$(/usr/bin/mktemp -d "${TMPDIR:-/tmp}/gam-node.XXXXXXXX")
archive="$work/node.tar.gz"
echo "Using temporary Node.js $version for this command." >&2
run_child /usr/bin/curl -q -fsSL --proto '=https' --proto-redir '=https' \
  --connect-timeout 15 --max-time 300 --retry 2 \
  "https://nodejs.org/dist/$version/$package.tar.gz" -o "$archive"
digest=$(/usr/bin/shasum -a 256 "$archive")
if [[ ${digest%% *} != "$expected" ]]; then
  echo "Node.js archive SHA-256 mismatch." >&2
  exit 1
fi
run_child /usr/bin/tar -xzf "$archive" -C "$work" "$package/bin/node"
run_child /usr/bin/env -u NODE_OPTIONS -u NODE_PATH -u NODE_COMPILE_CACHE \
  "$work/$package/bin/node" "$script_dir/install.mjs" "$@"
