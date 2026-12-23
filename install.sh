#!/bin/sh
# Install didithold as a command-line tool.
#
# Read this file before you run it. It does one thing: it asks uv (or, if uv is not there,
# pipx) to install didithold from its GitHub repository at a fixed version tag. It needs no
# sudo, downloads no other installer, and changes nothing else on your machine.
#
#   curl -fsSL https://raw.githubusercontent.com/RuikunWang506/didithold/v0.2.0/install.sh -o install.sh
#   sh install.sh
#
# Settings, all optional:
#   DIDITHOLD_VERSION  the tag to install (default: v0.2.0)
#   DIDITHOLD_SOURCE   install from this source instead (a git URL, a local folder or a wheel)

set -eu

version="${DIDITHOLD_VERSION:-v0.2.0}"
source="${DIDITHOLD_SOURCE:-git+https://github.com/RuikunWang506/didithold@${version}}"

say() { printf '%s\n' "$*"; }

if command -v uv >/dev/null 2>&1; then
    say "Installing didithold with uv from: ${source}"
    uv tool install --force "${source}"
elif command -v pipx >/dev/null 2>&1; then
    say "Installing didithold with pipx from: ${source}"
    pipx install --force "${source}"
else
    say "didithold needs uv or pipx to install it, and neither was found."
    say "Install one of them first, then run this script again:"
    say "  uv:   https://docs.astral.sh/uv/getting-started/installation/"
    say "  pipx: https://pipx.pypa.io/stable/installation/"
    exit 1
fi

if command -v didithold >/dev/null 2>&1; then
    say "Installed: $(didithold --version)"
    say "Check it on this machine with: didithold selftest --quick"
else
    say "Installed, but 'didithold' is not on your PATH yet."
    if command -v uv >/dev/null 2>&1; then
        say "Run 'uv tool update-shell', then open a new terminal."
    else
        say "Run 'pipx ensurepath', then open a new terminal."
    fi
fi
