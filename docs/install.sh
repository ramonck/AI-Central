#!/bin/sh
# Installs Skynet on this Mac or Linux computer, without administrator. Nothing needs to be installed before.
#   curl -fsSL https://ramonck.github.io/Skynet/install.sh | sh
# To connect this computer to a Skynet server you already have, add its address:
#   curl -fsSL https://ramonck.github.io/Skynet/install.sh | sh -s -- https://YOUR-SERVER
# It brings its own Python, checked against the sums below, and then runs computer/install.py. SKYNET_SOURCE uses a local copy of the code.
set -eu

VERSION=3.13.18 BUILD=20261215

main() {
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) SYSTEM=aarch64-apple-darwin SUM=d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8 ;;
    Darwin-x86_64) SYSTEM=x86_64-apple-darwin SUM=f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0 ;;
    Linux-aarch64) SYSTEM=aarch64-unknown-linux-gnu SUM=6ba18019c976442543df14609e3c8d32943a85dff417900cea3fc9290a61748d ;;
    Linux-x86_64) SYSTEM=x86_64-unknown-linux-gnu SUM=ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7 ;;
    *) echo "Skynet does not run on this system yet: $(uname -s) $(uname -m)" >&2; exit 1 ;;
  esac
  [ "$(id -u)" != 0 ] || [ -n "${SKYNET_SOURCE:-}" ] || { echo "Run it without sudo: it is for one person. For a server, see the README." >&2; exit 1; }
  TEMP=$(mktemp -d)
  trap 'rm -rf "$TEMP"' EXIT
  trap 'exit 1' INT TERM
  PYTHONS="$HOME/.skynet-python"
  PYTHON="$PYTHONS/$VERSION-$BUILD/bin/python3"
  if [ ! -x "$PYTHON" ]; then
    echo "Skynet: 1/2 Python"
    curl -fL --progress-bar -o "$TEMP/python.tar.gz" \
      "https://github.com/astral-sh/python-build-standalone/releases/download/$BUILD/cpython-$VERSION%2B$BUILD-$SYSTEM-install_only_stripped.tar.gz"
    if command -v sha256sum >/dev/null; then FOUND=$(sha256sum "$TEMP/python.tar.gz"); else FOUND=$(shasum -a 256 "$TEMP/python.tar.gz"); fi
    [ "${FOUND%% *}" = "$SUM" ] || { echo "The download of Python is not the expected one. Nothing was installed. Try again." >&2; exit 1; }
    mkdir -p "$PYTHONS" "$TEMP/python"
    tar xzf "$TEMP/python.tar.gz" -C "$TEMP/python"
    rm -rf "${PYTHONS:?}/$VERSION-$BUILD"
    mv "$TEMP/python/python" "$PYTHONS/$VERSION-$BUILD"
  fi
  if [ -n "${SKYNET_SOURCE:-}" ]; then
    SOURCE=$SKYNET_SOURCE
  else
    echo "Skynet: 2/2 Skynet"
    SOURCE="$TEMP/skynet"
    mkdir "$SOURCE"
    curl -fsSL -o "$TEMP/skynet.tar.gz" https://codeload.github.com/ramonck/Skynet/tar.gz/refs/heads/main
    tar xzf "$TEMP/skynet.tar.gz" -C "$SOURCE" --strip-components 1
  fi
  # The answers come from the keyboard, because this script itself may be arriving through the standard input
  if [ -z "${SKYNET_SOURCE:-}" ] && (: </dev/tty) 2>/dev/null; then
    "$PYTHON" "$SOURCE/computer/install.py" setup "$@" </dev/tty
  else
    "$PYTHON" "$SOURCE/computer/install.py" setup "$@"
  fi
  for OLD in "$PYTHONS"/*; do
    [ "$OLD" = "$PYTHONS/$VERSION-$BUILD" ] || rm -rf "$OLD"
  done
}

main "$@"
