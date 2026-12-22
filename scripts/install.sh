#!/usr/bin/env bash
# Install agent-toolbelt skills or preview the managed files it would write.
set -euo pipefail

usage() {
  cat <<EOF
usage: $0 claude|cursor [skill ...] [--project] [--dry-run]

  claude    ~/.claude/skills (or ./.claude/skills with --project)
  cursor    ./.cursor/rules (run inside your project)

With no skill names, selects all skills.
--project selects a local install for the claude target.
--dry-run lists CREATE, UNCHANGED, REPLACE, or BLOCKED without writing files.
EOF
}

target="${1:-}"
case "$target" in
  --help|-h) usage; exit 0 ;;
  claude|cursor) shift ;;
  *) usage >&2; exit 2 ;;
esac
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project=0
preview=0
names=()
for arg in "$@"; do
  case "$arg" in
    --project) project=1 ;;
    --dry-run) preview=1 ;;
    --help|-h) usage; exit 0 ;;
    --*) echo "unknown option: $arg" >&2; exit 2 ;;
    *) names+=("$arg") ;;
  esac
done
if [ ${#names[@]} -eq 0 ]; then
  for d in "$here"/skills/*/; do names+=("$(basename "$d")"); done
fi

case "$target" in
  claude)
    source_rel="SKILL.md"
    if [ "$project" -eq 1 ]; then root="./.claude"
    elif [ -z "${HOME:-}" ]; then
      echo "error: HOME is not set; set HOME or use --project for a local install" >&2
      exit 1
    else root="$HOME/.claude"
    fi
    dest="$root/skills" ;;
  cursor)
    source_rel="rule.mdc"
    root="./.cursor"
    dest="$root/rules" ;;
esac

blocked_dir() {
  if [ -L "$1" ]; then
    printf 'refusing to install into symlink: %s' "$1"
  elif [ -e "$1" ] && [ ! -d "$1" ]; then
    printf 'not a directory: %s' "$1"
  fi
}

inspect() {
  local source="$1" output="$2" problem status parent
  if [ ! -f "$source" ] || [ ! -r "$source" ]; then
    printf 'missing source file or unreadable source: %s' "$source"
    return
  fi
  for parent in "$root" "$dest" "${output%/*}"; do
    problem="$(blocked_dir "$parent")"
    if [ -n "$problem" ]; then printf '%s' "$problem"; return; fi
  done
  if [ -L "$output" ] || { [ -e "$output" ] && [ ! -f "$output" ]; }; then
    printf 'refusing to replace non-regular destination: %s' "$output"
  elif [ ! -e "$output" ]; then
    printf 'CREATE'
  elif cmp -s "$source" "$output"; then
    printf 'UNCHANGED'
  else
    status=$?
    if [ "$status" -eq 1 ]; then printf 'REPLACE'
    else printf 'cannot compare managed file: %s' "$output"
    fi
  fi
}

copy_file() {
  local source="$1" output="$2" temp mode
  temp="$(mktemp "$output.XXXXXX")"
  # mktemp creates the staging file 0600, and mv would carry that onto the
  # installed file. Match a plain copy instead: keep an existing file's
  # mode, otherwise use 0666 masked by the umask.
  if [ -e "$output" ]; then
    mode="$(stat -c %a "$output" 2>/dev/null || stat -f %Lp "$output")"
  else
    mode="$(printf '%o' $((0666 & ~0$(umask))))"
  fi
  if ! cp "$source" "$temp" || ! chmod "$mode" "$temp" || ! mv -f "$temp" "$output"; then
    rm -f "$temp"
    return 1
  fi
}

sources=()
outputs=()
seen=" "
blocked=0
for name in "${names[@]}"; do
  if [[ ! "$name" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ || ! -d "$here/skills/$name" || -L "$here/skills/$name" ]]; then
    echo "unknown skill: $name" >&2
    blocked=1
    continue
  fi
  if [[ "$seen" == *" $name "* ]]; then continue; fi
  seen+="$name "
  source="$here/skills/$name/$source_rel"
  if [ "$target" = "claude" ]; then output="$dest/$name/SKILL.md"
  else output="$dest/$name.mdc"; fi
  state="$(inspect "$source" "$output")"
  case "$state" in
    CREATE|UNCHANGED|REPLACE)
      sources+=("$source"); outputs+=("$output")
      if [ "$preview" -eq 1 ]; then printf '%-9s %s\n' "$state" "$output"; fi ;;
    *)
      blocked=1
      if [ "$preview" -eq 1 ]; then printf 'BLOCKED   %s (%s)\n' "$output" "$state"
      else printf '%s\n' "$state" >&2; fi ;;
  esac
done

if [ "$blocked" -ne 0 ]; then exit 1; fi
if [ "$preview" -eq 1 ]; then exit 0; fi

for i in "${!outputs[@]}"; do
  source="${sources[$i]}"
  output="${outputs[$i]}"
  # Recheck managed paths before each write in case they changed after preflight.
  state="$(inspect "$source" "$output")"
  case "$state" in
    UNCHANGED) ;;
    CREATE|REPLACE) mkdir -p "${output%/*}"; copy_file "$source" "$output" ;;
    *) printf '%s\n' "$state" >&2; exit 1 ;;
  esac
  if [ "$target" = "claude" ]; then dest_label="${output%/*}"
  else dest_label="$output"; fi
  skill="${source%/*}"
  printf 'installed %s -> %s\n' "${skill##*/}" "$dest_label"
done
