// Repo self-check: plugins/ ↔ marketplace.json ↔ enabledPlugins sync, and no dated model IDs in ticket-routing or setup-dsh. No network.
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs';

const repo = dirname(fileURLToPath(import.meta.url));

// --- Plugin marketplace sync: plugins/ ↔ marketplace.json ↔ enabledPlugins ----
const pluginsDir = join(repo, 'plugins');
if (existsSync(pluginsDir)) {
  const dirs = readdirSync(pluginsDir, { withFileTypes: true })
    .filter((e) => e.isDirectory()).map((e) => e.name).sort();

  const mkt = JSON.parse(readFileSync(join(repo, '.claude-plugin', 'marketplace.json'), 'utf8'));
  const settings = JSON.parse(readFileSync(join(repo, '.claude', 'settings.json'), 'utf8'));
  const enabled = settings.enabledPlugins || {};

  const mktByName = new Map(mkt.plugins.map((p) => [p.name, p]));
  const mktSources = new Set(mkt.plugins.map((p) => p.source));
  // Opt-out list lives in the generator: OPT_OUT="name ..." (listed, never enabled).
  const genSrc = readFileSync(join(repo, 'scripts', 'gen-marketplace.sh'), 'utf8');
  const optOut = new Set((genSrc.match(/^OPT_OUT="([^"]*)"/m)?.[1] ?? '').split(/\s+/).filter(Boolean));

  for (const name of dirs) {
    const mf = join(pluginsDir, name, '.claude-plugin', 'plugin.json');
    assert.ok(existsSync(mf), `plugins/${name} has .claude-plugin/plugin.json`);
    const pname = JSON.parse(readFileSync(mf, 'utf8')).name;
    assert.equal(pname, name, `plugins/${name} plugin.json name matches dir`);
    assert.ok(mktByName.has(pname), `${pname} listed in marketplace.json`);
    assert.ok(mktSources.has(`./plugins/${name}`), `marketplace source ./plugins/${name} present`);
    if (optOut.has(pname)) {
      assert.equal(enabled[`${pname}@dsh`], undefined, `${pname} opted out, absent from enabledPlugins`);
    } else {
      assert.equal(enabled[`${pname}@dsh`], true, `${pname}@dsh enabled in settings.json`);
    }
  }
  // No stale entries pointing at non-existent dirs.
  for (const p of mkt.plugins) {
    assert.ok(dirs.includes(p.name), `marketplace plugin ${p.name} has a plugins/ dir`);
    assert.ok(statSync(join(repo, p.source)).isDirectory(), `source ${p.source} exists`);
  }
  for (const key of Object.keys(enabled)) {
    const name = key.replace(/@dsh$/, '');
    assert.ok(dirs.includes(name), `enabledPlugins ${key} has a plugins/ dir`);
  }
  console.log(`ok: ${dirs.length} plugins — plugins/ ↔ marketplace.json ↔ enabledPlugins in sync`);
}

// --- Model map: ticket-routing and setup-dsh text keeps no dated model IDs ---
// Dated Codex (gpt-<n>…) and Gemini (gemini-<n>-…) IDs go stale; examples use placeholders.
const datedId = /\b(?:gpt-\d|gemini-\d+-)/;
for (const skill of ['ticket-routing', 'setup-dsh']) {
  const dir = join(repo, 'skills', 'engineering', skill);
  for (const f of readdirSync(dir).filter((n) => n.endsWith('.md'))) {
    const hit = readFileSync(join(dir, f), 'utf8').split('\n').findIndex((l) => datedId.test(l));
    assert.equal(hit, -1, `${skill}/${f}:${hit + 1} names a dated model ID; use a placeholder`);
  }
}
console.log('ok: ticket-routing and setup-dsh name no dated model IDs');
