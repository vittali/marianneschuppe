#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ruby_version="3.3.12"
ruby_root="$repo_root/.tools/ruby-$ruby_version"
gem_root="$repo_root/.tools/gems"
cache_dir="$repo_root/.tools/cache"
# The Ubuntu 22.04 build supports hosts with glibc 2.35 and newer.
ruby_archive="$cache_dir/ruby-$ruby_version-ubuntu-22.04-x64.tar.gz"
ruby_url="https://github.com/ruby/ruby-builder/releases/download/ruby-$ruby_version/$(basename "$ruby_archive")"

mkdir -p "$cache_dir"

if [[ ! -x "$ruby_root/bin/ruby" ]]; then
  if [[ ! -f "$ruby_archive" ]]; then
    curl --fail --location --output "$ruby_archive" "$ruby_url"
  fi

  mkdir -p "$ruby_root"
  tar -xzf "$ruby_archive" -C "$ruby_root" --strip-components=1
fi

export LOCAL_RUBY_ROOT="$ruby_root"
export LD_LIBRARY_PATH="$ruby_root/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export RUBYLIB="$ruby_root/lib/ruby/3.3.0:$ruby_root/lib/ruby/3.3.0/x86_64-linux${RUBYLIB:+:$RUBYLIB}"
export GEM_HOME="$gem_root"
export GEM_PATH="$gem_root:$ruby_root/lib/ruby/gems/3.3.0"
export GEM_SPEC_CACHE="$repo_root/.tools/gem-spec-cache"
export BUNDLE_USER_HOME="$repo_root/.tools/bundler"

install_gem() {
  local name="$1"
  local version="$2"
  local gem_file="$cache_dir/$name-$version.gem"

  if "$ruby_root/bin/ruby" -e "gem '$name', '=$version'" 2>/dev/null; then
    return
  fi

  if [[ ! -f "$gem_file" ]]; then
    curl --fail --location --output "$gem_file" \
      "https://rubygems.org/downloads/$name-$version.gem"
  fi

  "$ruby_root/bin/ruby" "$ruby_root/bin/gem" install \
    --local "$gem_file" \
    --install-dir "$gem_root" \
    --bindir "$gem_root/bin" \
    --no-document
}

install_gem bundler 2.6.9
install_gem asciidoctor 2.0.26

"$ruby_root/bin/ruby" --version
"$ruby_root/bin/ruby" "$gem_root/bin/bundle" --version
"$ruby_root/bin/ruby" "$gem_root/bin/asciidoctor" --version
