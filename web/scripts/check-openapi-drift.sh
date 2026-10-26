#!/usr/bin/env sh
set -e
cd "$(dirname "$0")/.."
npm run generate:api
git diff --exit-code openapi.json
