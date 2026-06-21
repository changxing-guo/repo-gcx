#!/bin/bash

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AOSP_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
CONFIG_DIR="$SCRIPT_DIR/config"

BASE_URL="https://aosp.tuna.tsinghua.edu.cn/platform"

die() { echo "$@"; exit 1; }

read_repos() {
  local file="$1"
  [ -f "$file" ] || die "❌ Config not found: $file"
  while IFS= read -r line; do
    [[ "$line" =~ ^#.*$ || -z "$line" ]] && continue
    REPOS+=("$line")
  done < "$file"
}

foreach_repo() {
  local action=$1; shift
  for e in "${REPOS[@]}"; do
    local remote="${e%%:*}"
    local local_path="${e##*:}"
    $action "$remote" "$AOSP_ROOT/$local_path" "$@"
  done
}

do_init() {
  local branch=$1
  foreach_repo _do_init "$branch"
}

_do_init() {
  local remote=$1 dest=$2 branch=$3
  if [ -d "$dest/.git" ]; then
    echo "==> [$dest] 切换到 $branch"
    cd "$dest"
    git fetch origin
    git checkout -B "$branch" "origin/$branch"
    cd - > /dev/null
  else
    echo "==> [$dest] clone $branch"
    git clone "$BASE_URL/$remote" -b "$branch" "$dest"
  fi
}

do_sync() {
  foreach_repo _do_sync
}

_do_sync() {
  local dest=$2
  [ -d "$dest/.git" ] || return
  echo "==> Pulling $dest"
  cd "$dest"
  git pull
  cd - > /dev/null
}

do_switch() {
  foreach_repo _do_switch "$1"
}

_do_switch() {
  local dest=$2 branch=$3
  [ -d "$dest/.git" ] || return
  echo "==> [$dest] 切换到 $branch"
  cd "$dest"
  git fetch origin
  git checkout -B "$branch" "origin/$branch"
  cd - > /dev/null
}

do_checkout() {
  local dest="$AOSP_ROOT/$1"
  local ref=$2
  [ -d "$dest/.git" ] || { echo "❌ Not found: $dest"; return; }
  echo "==> [$dest] checkout $ref"
  cd "$dest"
  git checkout "$ref"
  cd - > /dev/null
}

# ===== main =====
[ $# -lt 2 ] && {
  echo "Usage:"
  echo "  $0 <config> init <branch>"
  echo "  $0 <config> sync"
  echo "  $0 <config> switch <branch>"
  echo "  $0 <config> checkout <path> <ref>"
  exit 1
}

CONFIG="$CONFIG_DIR/$1.conf"
shift
REPOS=()
read_repos "$CONFIG"

case "$1" in
  init)    do_init "$2" ;;
  sync)    do_sync ;;
  switch)  do_switch "$2" ;;
  checkout) do_checkout "$2" "$3" ;;
  *)       die "Unknown command: $1" ;;
esac