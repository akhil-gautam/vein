#!/bin/sh
# Installs the `vein` command into ~/.vein/bin from a GitHub release, after checking its SHA-256.
#
#   curl -fsSL https://raw.githubusercontent.com/akhil-gautam/vein/main/install.sh | sh
#
# VEIN_VERSION=0.1.0 picks a version instead of the latest. VEIN_INSTALL_DIR picks another folder.
set -eu

repo=https://github.com/akhil-gautam/vein

die() { echo "vein install: $*" >&2; exit 1; }

# Everything runs from main, so a download cut short runs nothing.
main() {
  command -v curl >/dev/null 2>&1 || die "curl is needed"
  case "$(uname -sm)" in
    "Darwin arm64") platform=macos-arm64 ;;
    "Linux x86_64") platform=linux-x86_64 ;;
    "Linux aarch64") platform=linux-arm64 ;;
    *) die "there is no program for $(uname -sm). Vein runs on macOS arm64, and on Linux x86_64 and arm64" ;;
  esac

  version=${VEIN_VERSION:-}
  if [ -z "$version" ]; then
    latest=$(curl -fsSLI --proto '=https' -o /dev/null -w '%{url_effective}' "$repo/releases/latest") ||
      die "can't reach $repo"
    version=${latest##*/v}
  fi
  version=${version#v}
  case "$version" in
    "" | *[!0-9A-Za-z.-]*) die "can't tell which version to install (got \"$version\")" ;;
  esac

  folder=${VEIN_INSTALL_DIR:-$HOME/.vein/bin}
  archive=vein-$version-$platform.tar.gz
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  trap 'exit 1' INT TERM

  echo "Downloading vein $version for $platform"
  for file in "$archive" SHA256SUMS.txt; do
    curl -fsSL --proto '=https' -o "$work/$file" "$repo/releases/download/v$version/$file" ||
      die "can't download $file for version $version"
  done

  want=$(awk -v name="$archive" '$2 == name { print $1 }' "$work/SHA256SUMS.txt")
  if command -v sha256sum >/dev/null 2>&1; then
    got=$(sha256sum "$work/$archive" | awk '{ print $1 }')
  else
    got=$(shasum -a 256 "$work/$archive" | awk '{ print $1 }')
  fi
  if [ -z "$want" ] || [ "$want" != "$got" ]; then die "the checksum of $archive doesn't match, so nothing was installed"; fi

  tar -xzf "$work/$archive" -C "$work" vein
  mkdir -p "$folder"
  # A rename, so a `vein` that is running is never overwritten in place.
  mv "$work/vein" "$folder/.vein.new"
  chmod 755 "$folder/.vein.new"
  mv "$folder/.vein.new" "$folder/vein"
  echo "Installed $("$folder/vein" version) to $folder/vein"

  case ":$PATH:" in
    *":$folder:"*) ;;
    *) printf '\nAdd it to your PATH:\n  export PATH="%s:$PATH"\n' "$folder" ;;
  esac
  command -v blood >/dev/null 2>&1 || [ -x "$HOME/.blood/bin/blood" ] ||
    printf '\nVein also needs Blood:\n  curl -fsSL https://blood-lang.org/install.sh | sh\n'
}

main
