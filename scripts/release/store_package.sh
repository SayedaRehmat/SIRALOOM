#!/usr/bin/env bash
# store_package.sh VERSION FILE...  Keeps the files of a release in a draft release of the repository (uses gh).
# A package has 1.7 GB; the storage for workflow files of a private repository holds 0.5 GB. A draft is seen only by people who may write here.
set -euo pipefail
version="$1"; shift
gh release view "v$version" --repo "$GITHUB_REPOSITORY" > /dev/null 2>&1 ||
  gh release create "v$version" --repo "$GITHUB_REPOSITORY" --draft --prerelease --target "$GITHUB_SHA" --title "SIRALOOM $version" --notes "Built from $GITHUB_SHA."
gh release upload "v$version" "$@" --clobber --repo "$GITHUB_REPOSITORY"
