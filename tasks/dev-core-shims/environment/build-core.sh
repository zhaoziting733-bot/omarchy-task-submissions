#!/bin/bash
build_core() (
  command -v go >/dev/null || exit 1
  cd "$1" || exit 1
  CGO_ENABLED=0 go build -trimpath -o "$2" .
)
