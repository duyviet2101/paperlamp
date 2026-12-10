#!/usr/bin/env bash
# Merge upstream PaperRead into PaperLamp main, test, rebuild, install.
#
#   scripts/local-update.sh            # fetch + merge upstream + test + build + install
#   scripts/local-update.sh --continue # after resolving a merge conflict: commit the merge, then test/build/install
#   scripts/local-update.sh --build    # skip git, just test + build + install the current checkout
#
# EasyRead (Edwardxlai/easyread) cannot be merged (different layout). The script lists its new commits
# since the marker in docs/easyread-sync.md; port useful ones with scripts/local_port_easyread.py.
#
# Patches are described in LOCAL_PATCHES.md. Nothing is pushed; push main to origin yourself.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BRANCH="main"
UPSTREAM="upstream/main"   # YuriyLin/PaperRead; origin is duyviet2101/paperlamp
APP="/Applications/PaperLamp.app"
OLD_APP="/Applications/PaperRead.app"   # local builds before the PaperLamp rename
cd "$ROOT"
PY="$ROOT/.venv/bin/python"

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

git_step() {
  if [ "${1:-}" = "--continue" ]; then
    say "Finishing merge"
    GIT_EDITOR=true git commit --no-edit
    return
  fi
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Working tree has uncommitted changes. Commit or stash them first:"; git status --short; exit 1
  fi
  git switch "$BRANCH"
  say "Fetching upstream (PaperRead) and EasyRead"
  git remote get-url upstream >/dev/null 2>&1 || git remote add upstream https://github.com/YuriyLin/PaperRead.git
  git fetch upstream
  git remote get-url easyread >/dev/null 2>&1 || git remote add easyread https://github.com/Edwardxlai/easyread.git
  git fetch -q easyread || echo "(could not fetch EasyRead; skipping its report)"
  local behind
  behind=$(git rev-list --count "HEAD..$UPSTREAM")
  echo "Upstream has $behind new commit(s)."
  git tag -f "local-backup-$(date +%Y%m%d-%H%M%S)" HEAD >/dev/null
  say "Merging $UPSTREAM into $BRANCH"
  # Merge, not rebase: main is published, so its history must not be rewritten.
  if ! git merge --no-edit "$UPSTREAM"; then
    cat <<'EOF'

Merge stopped on a conflict. To resolve:
  1. git status                       # see conflicted files
  2. edit the files (for easyread/web/i18n/en.json keep BOTH sides' entries; it is a flat JSON object;
     README.md is PaperLamp's own, keep ours: git checkout --ours README.md)
  3. git add <files>
  4. scripts/local-update.sh --continue
To give up and return to the previous state:  git merge --abort
(A backup tag local-backup-<time> points at the pre-update commit.)
EOF
    exit 1
  fi
}

case "${1:-}" in
  --build) ;;
  --continue) git_step --continue ;;
  *) git_step ;;
esac

easyread_report() {
  local mark
  mark=$(sed -n 's/.*synced-through: \([0-9a-f]*\).*/\1/p' docs/easyread-sync.md 2>/dev/null | head -1)
  if [ -n "$mark" ] && git rev-parse -q --verify "easyread/main" >/dev/null; then
    local n
    n=$(git rev-list --count --no-merges "$mark..easyread/main" 2>/dev/null || echo 0)
    say "EasyRead: $n new commit(s) since $mark (review, then port with scripts/local_port_easyread.py <commit>)"
    git log --no-merges --format='  %h %ad %s' --date=short "$mark..easyread/main" | head -40
  fi
}
[ "${1:-}" = "--build" ] || easyread_report

say "Installing dependencies"
if command -v uv >/dev/null; then uv pip install -q --python "$PY" -e . pyinstaller; else "$PY" -m pip install -q -e . pyinstaller; fi
npm install --no-audit --no-fund --silent
git checkout -- package-lock.json 2>/dev/null || true  # npm may rewrite the upstream lock file; keep the tree clean

say "Running tests"
"$PY" -m unittest discover -s tests -q
"$PY" scripts/i18n_check.py >/dev/null || { "$PY" scripts/i18n_check.py | grep -v "用不到"; exit 1; }
if ! "$PY" scripts/local_i18n_scan.py; then
  echo "New Chinese UI strings above have no English yet. Add them to easyread/web/i18n/en.json, commit, then rerun with --build."
  exit 1
fi

write_sync_marks() {  # commits this build is based on, read by electron/local-sync-check.cjs at launch
  local pr er
  pr=$(git merge-base HEAD "$UPSTREAM")
  er=$(sed -n 's/.*synced-through: \([0-9a-f]*\).*/\1/p' docs/easyread-sync.md 2>/dev/null | head -1)
  er=$(git rev-parse -q --verify "$er^{commit}" 2>/dev/null || echo "$er")
  printf '{"paperread": {"repo": "YuriyLin/PaperRead", "base": "%s"}, "easyread": {"repo": "Edwardxlai/easyread", "base": "%s"}}\n' \
    "$pr" "$er" > electron/local-sync.json
}
write_sync_marks

say "Building backend and app"
"$PY" scripts/build_backend.py > build-backend.log 2>&1 || { tail -20 build-backend.log; exit 1; }
npx electron-builder --mac dir --publish never > build-app.log 2>&1 || { tail -20 build-app.log; exit 1; }

say "Installing to $APP"
osascript -e 'quit app "PaperLamp"' 2>/dev/null || true
osascript -e 'quit app "PaperRead"' 2>/dev/null || true
for _ in $(seq 1 20); do pgrep -f "$APP/Contents/MacOS/PaperLamp|$OLD_APP/Contents/MacOS/PaperRead" >/dev/null || break; sleep 1; done
stamp=$(date +%Y%m%d-%H%M%S)
if [ -d "$APP" ]; then mv "$APP" "$HOME/.Trash/PaperLamp-$stamp.app"; fi
# The old local build is replaced by PaperLamp; data in ~/PaperRead stays where it is.
if [ -d "$OLD_APP" ]; then mv "$OLD_APP" "$HOME/.Trash/PaperRead-$stamp.app"; fi
cp -R "$ROOT/dist/electron/mac-arm64/PaperLamp.app" "$APP"
xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true
open -a "$APP"
say "Done: $(git log --oneline -1)"
