#!/bin/bash
set -eu
export LC_ALL=C
source "$(dirname "$0")/build-core.sh"
mode=$1 root=$2 packages=$3 before=$4 after=$5
mkdir -p "$root/bin"

for mod in "$root"/cmd/*/go.mod; do
  [[ -f $mod ]] || continue
  dir=${mod%/go.mod}
  name=${dir##*/}-core
  target=$root/bin/$name
  if build_core "$dir" "$target"; then
    continue
  fi
  if [[ $mode == update && $before == "$after" && -x $target ]]; then
    echo "$name: kept" >&2
  elif [[ -x $packages/$name ]]; then
    rm -f -- "$target"
    echo "$name: packaged" >&2
  elif [[ $mode == link ]]; then
    echo "$name: unavailable" >&2
    exit 1
  else
    rm -f -- "$target"
    echo "$name: pending" >&2
  fi
done
