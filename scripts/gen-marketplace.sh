#!/usr/bin/env bash
set -euo pipefail

# Generate .claude-plugin/marketplace.json + refresh .claude/settings.json
# (extraKnownMarketplaces + enabledPlugins) from the vendored plugins/ tree.
# Run after vendor-plugins.sh, or after hand-adding a plugin dir.
# Every plugins/<name>/ must carry .claude-plugin/plugin.json (vendor normalizes this).

REPO="$(cd "$(dirname "$0")/.." && pwd)"
# GitHub repo of the marketplace, used for auto-install (extraKnownMarketplaces).
DSH_REPO="${DSH_REPO:-danielrispler/dsh}"
# First-party plugins listed in the marketplace but not auto-enabled. Names without a plugins/ folder are skipped.
OPT_OUT="he-sidecar"

python3 - "$REPO" "$DSH_REPO" "$OPT_OUT" <<'PY'
import json, os, sys
repo, gh_repo, opt_out = sys.argv[1], sys.argv[2], set(sys.argv[3].split())
pdir = os.path.join(repo, 'plugins')
names = sorted(d for d in os.listdir(pdir) if os.path.isdir(os.path.join(pdir, d)))
plugins, enabled = [], {}
for n in names:
    mf = os.path.join(pdir, n, '.claude-plugin', 'plugin.json')
    if not os.path.isfile(mf):
        sys.exit(f'error: plugins/{n} missing .claude-plugin/plugin.json (run vendor-plugins.sh)')
    j = json.load(open(mf))
    plugins.append({"name": j["name"], "source": f"./plugins/{n}", "description": j.get("description", "")})
    if j["name"] not in opt_out:
        enabled[f'{j["name"]}@dsh'] = True

mkt = {"name": "dsh", "owner": {"name": "Daniel Rispler"}, "plugins": plugins}
mp = os.path.join(repo, '.claude-plugin', 'marketplace.json')
os.makedirs(os.path.dirname(mp), exist_ok=True)
with open(mp, 'w') as f:
    json.dump(mkt, f, indent=2); f.write('\n')

# settings.json: refresh the two auto-install keys, preserve anything else already there.
sp = os.path.join(repo, '.claude', 'settings.json')
os.makedirs(os.path.dirname(sp), exist_ok=True)
cfg = json.load(open(sp)) if os.path.isfile(sp) else {}
cfg["extraKnownMarketplaces"] = {"dsh": {"source": {"source": "github", "repo": gh_repo}}}
cfg["enabledPlugins"] = enabled
with open(sp, 'w') as f:
    json.dump(cfg, f, indent=2); f.write('\n')

print(f'wrote marketplace.json ({len(plugins)} plugins) + .claude/settings.json')
PY
