#!/bin/bash
set -eu
app=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
export PATH="$tmp/tools:$PATH"
mkdir -p tools packages dev/{bin,cmd/{audio,computer,theme}}
touch dev/cmd/{audio,computer,theme}/go.mod
echo packaged >packages/computer-core
chmod +x packages/computer-core
cat > tools/go <<'SH'
#!/bin/bash
if [[ ${PWD##*/} == computer ]]; then
  echo 'mise ERROR No version is set for shim: go' >&2
  exit 1
fi
if [[ $1 == version ]]; then echo 'go version go1.27.5'; exit 0; fi
if [[ ${PWD##*/} == theme ]]; then
  echo partial >"$4"
  echo 'theme.go:3: missing return' >&2
  exit 1
fi
echo rebuilt >"$4"
chmod +x "$4"
SH
chmod +x tools/go
for mode in link update; do
  for core in audio computer theme; do
    echo original >"dev/bin/$core-core"
    chmod +x "dev/bin/$core-core"
  done
  echo "Running $mode"
  bash "$app/rebuild.sh" "$mode" "$tmp/dev" "$tmp/packages" a1 a1 || echo "$mode aborted"
  for core in audio computer theme; do
    if [[ -f dev/bin/$core-core ]]; then
      echo "$core $(cat "dev/bin/$core-core")"
    else
      echo "$core absent"
    fi
  done
done
