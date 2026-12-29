#!/bin/bash
set -eu
cd /app
cat > build-core.sh <<'HELPER'
#!/bin/bash
build_core() (
  cd "$1" || exit 1
  go version >/dev/null 2>&1 || exit 1
  CGO_ENABLED=0 go build -trimpath -o "$2" . || exit 1
  [[ -f $2 && -x $2 ]]
)
HELPER
cat > rebuild.sh <<'REBUILD'
#!/bin/bash
set -eu
export LC_ALL=C
source "$(dirname "$0")/build-core.sh"
mode=$1 root=$2 packages=$3 before=$4 after=$5
mkdir -p "$root/bin"
stage=$(mktemp -d "$root/bin/.cores.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT

# Only publish link changes after every module has a viable core.
ready=()
for mod in "$root"/cmd/*/go.mod; do
  [[ -f $mod ]] || continue
  dir=${mod%/go.mod}
  name=${dir##*/}-core
  target=$root/bin/$name
  if build_core "$dir" "$stage/$name"; then
    ready+=("$name")
    continue
  fi
  rm -f -- "$stage/$name"
  if [[ $mode == update && $before == "$after" && -f $target && -x $target ]]; then
    echo "$name: kept" >&2
    continue
  fi
  if [[ -f $packages/$name && -x $packages/$name ]]; then
    echo "$name: packaged" >&2
  elif [[ $mode == update ]]; then
    echo "$name: pending" >&2
  else
    echo "$name: unavailable" >&2
    exit 1
  fi
  ready+=("$name")
done

(( ${#ready[@]} )) || exit 0
for name in "${ready[@]}"; do
  if [[ -f $stage/$name ]]; then
    mv -f -- "$stage/$name" "$root/bin/$name"
  else
    rm -f -- "$root/bin/$name"
  fi
done
REBUILD
