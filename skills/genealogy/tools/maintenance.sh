#!/bin/bash
# Periodic project maintenance (about once a month or before a larger deploy). Read-only check, modifies nothing.
# Usage (from the project root): bash tools/maintenance.sh [--offline | --tidy-only]
#   1) web: npm audit (vulnerabilities) and npm outdated (stale packages) — requires network to registry.npmjs.org
#   2) data: tools/check.py and tests/run_all.sh (if present)
#   3) archives: tools/health.py --quick (skipped with --offline)
#   4) tidiness: extra files in root, work/, and documents/, uncommitted git changes, folder sizes
#      (--tidy-only: only section 4 — fast, offline; used by unit tests)
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  sed -n '2,8s/^# \{0,1\}//p' "$0"
  exit 0
fi
OFFLINE=0; [ "${1:-}" = "--offline" ] && OFFLINE=1
TIDY_ONLY=0; [ "${1:-}" = "--tidy-only" ] && TIDY_ONLY=1
FAILED=0

if [ "$TIDY_ONLY" -eq 0 ]; then
  echo "== 1) Web — packages"
  if [ "$OFFLINE" -eq 0 ]; then
    export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
    if [ -s "$NVM_DIR/nvm.sh" ]; then
      # shellcheck disable=SC1091
      . "$NVM_DIR/nvm.sh" >/dev/null
      if [ -f web/.nvmrc ]; then
        nvm use "$(tr -d '[:space:]' < web/.nvmrc)" >/dev/null || true
      fi
    fi
    if ! command -v node >/dev/null 2>&1; then
      echo "ERROR: node >= 22 is required (not found in PATH)" >&2
      FAILED=1
    else
      NODE_MAJOR="$(node -v | sed 's/^v//; s/\..*//')"
      if [ -z "$NODE_MAJOR" ] || [ "$NODE_MAJOR" -lt 22 ]; then
        echo "ERROR: Node.js >= 22 required, found $(node -v)" >&2
        FAILED=1
      fi
    fi
    if [ -f web/package.json ]; then
      (
        cd web
        npm audit --cache "${TMPDIR:-/tmp}/npm-maintenance" 2>&1 | grep -v "trust settings" | tail -4 || true
        echo "-- outdated (empty = all up to date):"
        npm outdated --cache "${TMPDIR:-/tmp}/npm-maintenance" 2>&1 | grep -vE "trust settings|npm notice" || true
      )
    fi
  else
    echo "(skipped — offline)"
  fi

  echo; echo "== 2) Data"
  CHECK_RC=0
  CHECK_OUT="$(python3 -I tools/check.py 2>&1)" || CHECK_RC=$?
  printf '%s\n' "$CHECK_OUT" | grep -iE "error" | head -20 || true
  WARN_COUNT="$(printf '%s\n' "$CHECK_OUT" | grep -ciE "warn" || true)"
  echo "warnings: $WARN_COUNT"
  if [ "$CHECK_RC" -ne 0 ]; then
    echo "ERROR: tools/check.py exited with code $CHECK_RC" >&2
    FAILED=1
  fi

  if [ -f tests/run_all.sh ]; then
    echo "-- test suite (tests/run_all.sh):"
    TESTS_RC=0
    TESTS_OUT="$(bash tests/run_all.sh 2>&1)" || TESTS_RC=$?
    printf '%s\n' "$TESTS_OUT" | grep -E "✔|✘|OK|FAILED|RESULT" || true
    if [ "$TESTS_RC" -ne 0 ]; then
      echo "ERROR: tests/run_all.sh exited with code $TESTS_RC" >&2
      FAILED=1
    fi
  fi

  if [ "$OFFLINE" -eq 0 ]; then
    echo; echo "== 3) Archive portals"
    HEALTH_RC=0
    HEALTH_OUT="$(python3 -I tools/health.py --quick 2>&1)" || HEALTH_RC=$?
    printf '%s\n' "$HEALTH_OUT" | tail -25
    if [ "$HEALTH_RC" -ne 0 ]; then
      echo "ERROR: tools/health.py exited with code $HEALTH_RC" >&2
      FAILED=1
    fi
  fi
fi

echo; echo "== 4) Tidiness"
echo "-- project root (expected: CLAUDE.md, notes_for_skill.md, README.md, AGENTS.md, GEMINI.md and directories):"
EXTRA_ROOT="$(ls -p | grep -v / | grep -vxE "CLAUDE\.md|notes_for_skill\.md|README\.md|AGENTS\.md|GEMINI\.md" || true)"
if [ -n "$EXTRA_ROOT" ]; then printf '%s\n' "$EXTRA_ROOT"; else echo "   OK"; fi

echo "-- work/ root (expected: README.md, caches, tokens, and tool outputs):"
if [ -d work ]; then
  EXTRA_WORK="$(ls -p work | grep -v / | grep -vE "^(README\.md|index\.sqlite|\.worker_secrets\.json|\.cuzk_token|search_queue\.md|search_queue_archive\.md|godparents\.md|evidence_check\.md|searched_books\.md|weak_links\.md)$" || true)"
  if [ -n "$EXTRA_WORK" ]; then printf '%s\n' "$EXTRA_WORK"; else echo "   OK"; fi
else
  echo "   OK"
fi

echo "-- documents/ root (expected: README.md only; files belong in subdirectories):"
LOOSE_DOCS="$(if [ -d documents ]; then ls -p documents | grep -v / | grep -vx "README\.md" || true; fi)"
if [ -n "$LOOSE_DOCS" ]; then printf '%s\n' "$LOOSE_DOCS" | sed 's/^/   CLUTTER: /'; else echo "   OK"; fi

FRAMES_COUNT="$(if [ -d work ]; then find work -maxdepth 1 -name 'frame_*.jpg' 2>/dev/null | wc -l | tr -d ' '; else echo 0; fi)"
echo "-- work/frame_*.jpg previews (delete after viewing): ${FRAMES_COUNT} files"
GIT_CHANGES="$( (git status --short 2>/dev/null || true) | wc -l | tr -d ' ' )"
echo "-- uncommitted changes: ${GIT_CHANGES}"
SIZE_WORK="$(if [ -d work ]; then du -sh work | cut -f1; else echo 0; fi)"
SIZE_PW="$(if [ -d .playwright-mcp ]; then du -sh .playwright-mcp | cut -f1; else echo 0; fi)"
if [ -d variants ]; then
  SIZE_VAR="$(du -sh variants | cut -f1)"
  echo "-- size: work ${SIZE_WORK}, variants ${SIZE_VAR}, .playwright-mcp ${SIZE_PW}"
else
  echo "-- size: work ${SIZE_WORK}, .playwright-mcp ${SIZE_PW}"
fi

exit "$FAILED"
