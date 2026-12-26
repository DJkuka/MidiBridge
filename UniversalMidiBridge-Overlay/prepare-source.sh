#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET="${1:-$PWD/android-usb-midi-bridge}"
REPO_URL="${2:-https://github.com/pfkellogg/android-usb-midi-bridge.git}"

if [[ ! -d "$TARGET/.git" ]]; then
  git clone "$REPO_URL" "$TARGET"
fi

mkdir -p "$TARGET/tools"
cp "$HERE/tools/apply-universal-midi-output.py" "$TARGET/tools/"
cp "$HERE/README-UNIVERSAL-MIDI-OUTPUT.md" "$TARGET/README-UNIVERSAL-MIDI-OUTPUT.md"

(
  cd "$TARGET"
  python3 tools/apply-universal-midi-output.py
)

echo
printf 'Patched source: %s\n' "$TARGET"
printf 'Build locally with: (cd "%s" && ./gradlew :app:assembleOssDebug)\n' "$TARGET"
printf 'For GitHub Actions, commit and push the patched checkout to your fork.\n'
