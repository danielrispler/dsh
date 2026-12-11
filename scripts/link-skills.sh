#!/usr/bin/env bash
set -euo pipefail

# Links the skills of the linked buckets into each agent's skill folder:
#   Claude Code  ~/.claude/skills/<name>   (symlink)
#   Codex        ~/.agents/skills/<name>   (symlink)
#   Antigravity  ~/.gemini/config/skills.json, one absolute entry per bucket
# deprecated/ is never linked. in-progress/ is linked so drafts
# can be tried in real repos before promotion.
# It also links dsh's commands into ~/.local/bin: dsh-outside-review.

REPO="$(cd "$(dirname "$0")/.." && pwd)"
BUCKETS=(engineering productivity in-progress)
DESTS=("$HOME/.claude/skills" "$HOME/.agents/skills")
GEMINI="$HOME/.gemini/config/skills.json"

for DEST in "${DESTS[@]}"; do
  # If DEST is a symlink that resolves into this repo, bail out to avoid
  # writing symlinks back into the repo's own skills/ tree.
  if [ -L "$DEST" ]; then
    resolved="$(readlink -f "$DEST")"
    case "$resolved" in
      "$REPO"|"$REPO"/*)
        echo "error: $DEST is a symlink into this repo ($resolved)." >&2
        echo "Remove it (rm \"$DEST\") and re-run; the script will recreate it as a real dir." >&2
        exit 1
        ;;
    esac
  fi
  mkdir -p "$DEST"

  # Drop links into this repo whose skill no longer exists (deleted or renamed).
  for link in "$DEST"/*; do
    [ -L "$link" ] || continue
    case "$(readlink "$link")" in
      "$REPO"/*) [ -e "$link" ] || { rm "$link"; echo "removed stale $link"; } ;;
    esac
  done

  for bucket in "${BUCKETS[@]}"; do
    dir="$REPO/skills/$bucket"
    [ -d "$dir" ] || continue
    for src in "$dir"/*/; do
      src="${src%/}"
      [ -f "$src/SKILL.md" ] || continue
      name="$(basename "$src")"
      target="$DEST/$name"
      if [ -e "$target" ] && [ ! -L "$target" ]; then
        echo "skipped $target: a real folder is there, not a link (remove it to link $name)" >&2
        continue
      fi
      ln -sfn "$src" "$target"
      echo "linked $target -> $src"
    done
  done
done

# Commands: dsh's tools on the PATH, linked into ~/.local/bin.
BIN="$HOME/.local/bin"
mkdir -p "$BIN"
ln -sfn "$REPO/tools/outside-review/outside-review.mjs" "$BIN/dsh-outside-review"
echo "linked $BIN/dsh-outside-review -> $REPO/tools/outside-review/outside-review.mjs"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "note: $BIN is not on your PATH; add it to run dsh-outside-review" >&2 ;;
esac

# Antigravity reads skill folders from config entries; paths must be absolute.
if [ -d "$(dirname "$GEMINI")" ]; then
  dirs=()
  for bucket in "${BUCKETS[@]}"; do
    [ -d "$REPO/skills/$bucket" ] && dirs+=("$REPO/skills/$bucket")
  done
  node - "$GEMINI" "${dirs[@]}" <<'JS'
const fs = require('fs');
const [file, ...dirs] = process.argv.slice(2);
const cfg = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, 'utf8')) : {};
cfg.entries ??= [];
for (const path of dirs) {
  if (cfg.entries.some((e) => e.path === path)) continue;
  cfg.entries.push({ path });
  console.log(`added Antigravity entry ${path}`);
}
fs.writeFileSync(file, JSON.stringify(cfg, null, 2) + '\n');
JS
fi
