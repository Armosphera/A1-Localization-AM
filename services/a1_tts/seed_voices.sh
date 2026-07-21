#!/bin/sh
# Install the exact pinned Armenian Piper evaluation voice from offline media.
set -eu

SOURCE_DIR="${1:?source directory containing the pinned v3 files}"
TARGET_DIR="${2:?target voice directory}"
MODEL="hy_AM-gor-medium.onnx"
CONFIG="hy_AM-gor-medium.onnx.json"
MODEL_SHA="1c91fc33fecbbfc6b7921f9d11fd7487a859053a3a1987147f5c361155b89e7c"
CONFIG_SHA="955e32363a4636fa13ca6b0cf70d12ac2f2745470b026e0919cd33d5f82cb19c"

verify() {
  file="$1"
  expected="$2"
  test -f "$file"
  test ! -L "$file"
  actual="$(shasum -a 256 "$file" | awk '{print $1}')"
  test "$actual" = "$expected"
}

verify "$SOURCE_DIR/$MODEL" "$MODEL_SHA"
verify "$SOURCE_DIR/$CONFIG" "$CONFIG_SHA"
mkdir -p "$TARGET_DIR"
chmod 0755 "$TARGET_DIR"

for file in "$MODEL" "$CONFIG"; do
  if test -e "$TARGET_DIR/$file"; then
    verify "$TARGET_DIR/$file" "$(test "$file" = "$MODEL" && printf '%s' "$MODEL_SHA" || printf '%s' "$CONFIG_SHA")"
    continue
  fi
  temporary="$TARGET_DIR/.${file}.tmp.$$"
  trap 'rm -f "$temporary"' EXIT HUP INT TERM
  cp "$SOURCE_DIR/$file" "$temporary"
  chmod 0444 "$temporary"
  mv "$temporary" "$TARGET_DIR/$file"
  trap - EXIT HUP INT TERM
done

verify "$TARGET_DIR/$MODEL" "$MODEL_SHA"
verify "$TARGET_DIR/$CONFIG" "$CONFIG_SHA"
printf '%s\n' "A1 Armenian Piper evaluation voice installed with exact hashes."
