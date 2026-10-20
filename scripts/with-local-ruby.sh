#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ruby_root="$repo_root/.tools/ruby-3.3.12"
gem_root="$repo_root/.tools/gems"

if [[ ! -x "$ruby_root/bin/ruby" || ! -f "$gem_root/bin/bundle" ]]; then
  echo "Repository-local Ruby is missing. Run: npm run bootstrap:local" >&2
  exit 1
fi

export LOCAL_RUBY_ROOT="$ruby_root"
export LD_LIBRARY_PATH="$ruby_root/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export RUBYLIB="$ruby_root/lib/ruby/3.3.0:$ruby_root/lib/ruby/3.3.0/x86_64-linux${RUBYLIB:+:$RUBYLIB}"
export GEM_HOME="$gem_root"
export GEM_PATH="$gem_root:$ruby_root/lib/ruby/gems/3.3.0"
export GEM_SPEC_CACHE="$repo_root/.tools/gem-spec-cache"
export BUNDLE_USER_HOME="$repo_root/.tools/bundler"
export XDG_CONFIG_HOME="$repo_root/.tools/config"
export XDG_CACHE_HOME="$repo_root/.tools/xdg-cache"
export XDG_DATA_HOME="$repo_root/.tools/xdg-data"
export npm_config_cache="$repo_root/.tools/npm-cache"
export PATH="$repo_root/scripts/local-bin:$gem_root/bin:$ruby_root/bin:$PATH"

exec "$@"
