#!/bin/sh
# Makes this clone commit as the project's owner, signed with the owner's key, so GitHub shows Verified.
# Usage: tools/git/sign-as-owner.sh
# Reads the private SSH key, base64 encoded, from BLOODCRAFT_SIGNING_KEY. The key is written outside the
# repository, and only this clone's settings change. Without the variable, it sets only the name and email.
set -eu

root=$(cd "$(dirname "$0")/../.." && pwd)
git -C "$root" config user.name Gabriel
git -C "$root" config user.email 7664963+GabeHirakawa@users.noreply.github.com

if [ -z "${BLOODCRAFT_SIGNING_KEY:-}" ]; then
    echo "BLOODCRAFT_SIGNING_KEY is not set: signing is unchanged" >&2
    exit 1
fi
if ! command -v ssh-keygen >/dev/null; then
    # A new cloud container has no package lists yet.
    { apt-get update && apt-get install -y openssh-client; } >/dev/null 2>&1 || {
        echo "ssh-keygen is missing and could not be installed: signing is unchanged" >&2
        exit 1
    }
fi

umask 077
directory=${XDG_CONFIG_HOME:-$HOME/.config}/bloodcraft
key=$directory/signing-key
mkdir -p "$directory"
rm -f "$key" "$key.pub"
if ! printf %s "$BLOODCRAFT_SIGNING_KEY" | base64 -di >"$key" 2>/dev/null ||
    ! ssh-keygen -y -P '' -f "$key" >"$key.pub" 2>/dev/null; then
    rm -f "$key" "$key.pub"
    echo "BLOODCRAFT_SIGNING_KEY is not a base64 encoded SSH key without a passphrase: signing is unchanged" >&2
    exit 1
fi

git -C "$root" config gpg.format ssh
git -C "$root" config gpg.ssh.program ssh-keygen
git -C "$root" config user.signingkey "$key"
git -C "$root" config commit.gpgsign true
echo "Commits are signed with $(ssh-keygen -lf "$key.pub")"
