#!/bin/sh
# Install optional PEM/DER roots from docker/certs/ into the Debian trust store.
set -eu

src="${1:-/tmp/custom-ca}"
installed=0

if [ ! -d "$src" ]; then
  exit 0
fi

for f in "$src"/*; do
  [ -f "$f" ] || continue
  case "$f" in
    *.crt|*.pem|*.cer) ;;
    *) continue ;;
  esac
  base=$(basename "$f" | sed 's/\.[^.]*$//')
  base=$(echo "$base" | tr -c 'A-Za-z0-9._-' '_')
  hash=$(openssl x509 -in "$f" -noout -subject_hash 2>/dev/null || echo "$base")
  dest="/usr/local/share/ca-certificates/${hash}-${base}.crt"
  if grep -q "BEGIN CERTIFICATE" "$f" 2>/dev/null; then
    cp "$f" "$dest"
  else
    openssl x509 -inform DER -in "$f" -out "$dest" 2>/dev/null || cp "$f" "$dest"
  fi
  installed=1
done

if [ "$installed" = 1 ]; then
  update-ca-certificates
fi
