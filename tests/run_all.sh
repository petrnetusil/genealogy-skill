#!/usr/bin/env bash
# Run all automated tests across three layers. From the repository root:
#   bash tests/run_all.sh          - Layer 1 (Python unittest) + Layer 2 (web data & gate tests)
#   bash tests/run_all.sh --all    - Also builds Astro and runs Layer 3 browser tests (outside sandbox)
# Exit code 0 = all executed layers passed.
set -u
cd "$(dirname "$0")/.."
RESULT=0

echo "== 1/3 Python tool tests (tests/test_*.py)"
if (cd tests && python3 -I -W ignore::ResourceWarning -m unittest discover -s . -p "test_*.py"); then
  echo "   [OK] passed"
else
  echo "   [FAIL] failed"; RESULT=1
fi

WEB_DIR=""
IS_PROJECT=0
if [ -f web/package.json ]; then
  WEB_DIR="web"
  IS_PROJECT=1
elif [ -f skills/genealogy/template/web/package.json ]; then
  WEB_DIR="skills/genealogy/template/web"
  IS_PROJECT=0
fi

if [ -n "$WEB_DIR" ] && [ -f "$WEB_DIR/.nvmrc" ]; then
  export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
  if [ -s "$NVM_DIR/nvm.sh" ]; then
    # shellcheck disable=SC1091
    . "$NVM_DIR/nvm.sh" >/dev/null
    if command -v nvm >/dev/null 2>&1; then
      nvm use "$(tr -d '[:space:]' < "$WEB_DIR/.nvmrc")" >/dev/null 2>&1 || true
    fi
  fi
fi

echo "== 2/3 Web data and gate tests"
if [ "$IS_PROJECT" -eq 1 ]; then
  DATA_OUT=$(cd "$WEB_DIR" && npm run data 2>&1); DATA_RC=$?
  if [ $DATA_RC -ne 0 ]; then
    echo "$DATA_OUT"
    echo "   [FAIL] failed (npm run data)"
    RESULT=1
  elif grep -q '"test:data"' "$WEB_DIR/package.json"; then
    OUT=$(cd "$WEB_DIR" && npm run test:data 2>&1); RC=$?
    if [ $RC -eq 0 ]; then
      echo "$OUT" | grep -E "^ℹ (pass|fail|skipped)" || true
      echo "   [OK] passed"
    else
      echo "$OUT"
      echo "   [FAIL] failed (npm run test:data)"
      RESULT=1
    fi
  else
    echo "   [SKIP] no test:data script in $WEB_DIR/package.json"
  fi
elif [ -n "$WEB_DIR" ] && grep -q '"test:data"' "$WEB_DIR/package.json"; then
  OUT=$(cd "$WEB_DIR" && npm run test:data 2>&1); RC=$?
  if [ $RC -eq 0 ]; then
    echo "$OUT" | grep -E "^ℹ (pass|fail|skipped)" || true
    echo "   [OK] passed"
  else
    echo "$OUT"
    echo "   [FAIL] failed (npm run test:data)"
    RESULT=1
  fi
else
  echo "   [SKIP] no web/ project or test:data script in $WEB_DIR/package.json"
fi

if [ "${1:-}" = "--all" ]; then
  echo "== 3/3 Astro build and browser tests (npm test)"
  if [ -n "${SANDBOX_RUNTIME:-}${ANTIGRAVITY_SANDBOX:-}${GEMINI_SANDBOX:-}${CODEX_SANDBOX:-}" ]; then
    echo "   [FAIL] NOT RUN: Chromium cannot start inside a sandbox – run --all outside the sandbox"
    RESULT=1
  elif [ -z "$WEB_DIR" ]; then
    echo "   [SKIP] no web directory found"
  else
    RUN_WEB="$WEB_DIR"
    TMP_PROJ=""
    if [ "$IS_PROJECT" -eq 0 ]; then
      TMP_PROJ="$(mktemp -d "${TMPDIR:-/tmp}/genealogy_all_XXXXXX")"
      trap '[ -n "${TMP_PROJ:-}" ] && rm -rf "$TMP_PROJ"' EXIT
      if ! python3 -I skills/genealogy/tools/new_project.py "$TMP_PROJ" --sample >/dev/null; then
        echo "   [FAIL] failed (new_project.py --sample)"
        RESULT=1
        RUN_WEB=""
      else
        if [ -d "$PWD/$WEB_DIR/node_modules" ]; then
          ln -s "$PWD/$WEB_DIR/node_modules" "$TMP_PROJ/web/node_modules"
        else
          npm --prefix "$TMP_PROJ/web" install >/dev/null
        fi
        RUN_WEB="$TMP_PROJ/web"
      fi
    fi
    if [ -n "$RUN_WEB" ]; then
      if [ "$IS_PROJECT" -eq 0 ]; then
        BUILD_OUT=$(cd "$RUN_WEB" && npm run data && npm run build 2>&1); BUILD_RC=$?
      else
        BUILD_OUT=$(cd "$RUN_WEB" && npm run build 2>&1); BUILD_RC=$?
      fi
      if [ $BUILD_RC -ne 0 ]; then
        echo "$BUILD_OUT"
        echo "   [FAIL] failed (npm run build)"
        RESULT=1
      elif grep -q '"test"' "$RUN_WEB/package.json"; then
        OUT=$(cd "$RUN_WEB" && npm test 2>&1); RC=$?
        if [ $RC -eq 0 ]; then
          echo "$OUT" | grep -E "^ℹ (pass|fail|skipped)" | sort -u || true
          echo "   [OK] passed"
        else
          echo "$OUT"
          echo "   [FAIL] failed (npm test)"
          RESULT=1
        fi
      else
        echo "   [SKIP] no test script in $RUN_WEB/package.json"
      fi
    fi
    if [ -n "$TMP_PROJ" ]; then
      rm -rf "$TMP_PROJ"
      TMP_PROJ=""
    fi
  fi
else
  echo "== 3/3 Browser tests skipped (pass --all to run)"
fi

if [ $RESULT -eq 0 ]; then
  echo "RESULT: all executed tests passed"
else
  echo "RESULT: SOME TESTS FAILED - see output above"
fi
exit $RESULT
