#!/bin/sh
set -eu

# Upstream repos can be checked out with core.autocrlf on Windows.
# Normalize each patched text file inside the image, leaving the checkout alone.
for change in "$@"; do
    sed -n 's|^+++ b/||p' "$change" | while IFS= read -r source; do
        sed -i 's/\r$//' "$source"
    done
    patch --batch --forward --fuzz=0 -p1 < "$change"
done
