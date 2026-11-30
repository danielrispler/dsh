"""Build a dsh visual explainer from template.html, resolving source references at a pinned revision.

Usage:
  python3 -I build.py <src-dir> <out.html> --repo <root> --rev <rev> [--scope TEXT] [--base REV] [--result REV]
  python3 -I build.py --self-test [--repo <golden repo root>]

Placeholders in <src-dir>/template.html:
  {{excerpt:path|start text|end text}}  -> <pre> with line numbers and escaped code
  {{ref:path|start text}}               -> path:N
  {{ref:path|start text|end text}}      -> path:N–M
  path@rev pins one placeholder to another revision.
  start text "outer>inner" finds inner as the first line after the unique line matching outer;
  end text "a>b" finds b as the first line after the first line matching a.
  "->" and "=>" are literal; write \\| or \\> for any other literal | or > (e.g. "Vec<T\\>").
  An empty scope part is an error, so a stray ">" never silently matches the next line.

Matching is an exact substring on single lines. The start (or the first scope part) must match exactly one line;
each later scope part and each end part take the first match strictly after the previous line.
"""

import argparse, datetime, hashlib, html, json, pathlib, re, subprocess, sys, tempfile

PLACEHOLDER = re.compile(r"\{\{(excerpt|ref):(.*?)\}\}(?!\})", re.S)


class BuildError(Exception):
    pass


def split_escaped(text, sep):
    parts, cur, i = [], "", 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text) and text[i + 1] in "|>":
            cur += text[i + 1] if text[i + 1] == sep else text[i : i + 2]
            i += 2
        elif text[i] == sep and not (sep == ">" and i and text[i - 1] in "-="):
            parts.append(cur)
            cur, i = "", i + 1
        else:
            cur += text[i]
            i += 1
    return parts + [cur]


def unescape(text):
    return text.replace("\\|", "|").replace("\\>", ">")


class Repo:
    def __init__(self, root):
        self.root, self.files, self.revs = str(root), {}, {}

    def full(self, rev):
        if rev not in self.revs:
            self.revs[rev] = self.git("rev-parse", "--verify", f"{rev}^{{commit}}").strip()
        return self.revs[rev]

    def lines(self, rev, path):
        key = (self.full(rev), path)
        if key not in self.files:
            self.files[key] = self.git("show", f"{key[0]}:{path}").split("\n")
        return self.files[key]

    def git(self, *args):
        run = subprocess.run(["git", "-C", self.root, *args], capture_output=True, text=True)
        if run.returncode:
            raise BuildError(f"git {' '.join(args)}: {run.stderr.strip()}")
        return run.stdout


def find(lines, needle, after, where):
    """1-based line numbers containing needle, strictly after line `after`."""
    hits = [n for n, line in enumerate(lines, 1) if n > after and needle in line]
    if not hits:
        raise BuildError(f"{where}: no line after {after} contains {needle!r}")
    return hits


def scope_parts(lines, text, where):
    parts = [unescape(part) for part in split_escaped(text, ">")]
    if "" in parts:
        raise BuildError(f"{where}: empty scope part in {text!r}; write \\> for a literal >")
    literal = unescape(text)
    if len(parts) > 1 and any(literal in line for line in lines):
        raise BuildError(f"{where}: {literal!r} also matches literally; write \\> for a literal >")
    return parts


def resolve(lines, start, end, where):
    scope = scope_parts(lines, start, where)
    hits = find(lines, scope[0], 0, where)
    if len(hits) != 1:
        listing = "\n".join(f"  {n}: {lines[n - 1].strip()}" for n in hits)
        raise BuildError(f"{where}: start {scope[0]!r} matches {len(hits)} lines:\n{listing}")
    a = hits[0]
    for part in scope[1:]:
        a = find(lines, part, a, where)[0]
    b = a
    for part in [] if end is None else scope_parts(lines, end, where):
        b = find(lines, part, b, where)[0]
    return a, b


def build_page(template, repo, rev):
    sources = []

    def substitute(match):
        kind, body = match.groups()
        where = match.group(0)
        parts = split_escaped(body, "|")
        if len(parts) not in ((3,) if kind == "excerpt" else (2, 3)):
            raise BuildError(f"{where}: expected {'path|start|end' if kind == 'excerpt' else 'path|start[|end]'}")
        target, start = parts[0], parts[1]
        end = parts[2] if len(parts) == 3 else None
        path, _, pinned = target.partition("@")
        full = repo.full(pinned or rev)
        lines = repo.lines(full, path)
        a, b = resolve(lines, start, end, where)
        text = "\n".join(lines[a - 1 : b])
        source = {"path": path, "lines": [a, b], "revision": full, "excerpt": text,
                  "sha256": hashlib.sha256(text.encode()).hexdigest()}
        if source not in sources:
            sources.append(source)
        if kind == "ref":
            return html.escape(f"{path}:{a}" if b == a else f"{path}:{a}–{b}")
        rows = "\n".join(f'<span class="ln">{n}</span>{html.escape(line)}' for n, line in zip(range(a, b + 1), lines[a - 1 : b]))
        return f"<pre>{rows}</pre>"

    rest = PLACEHOLDER.sub("", template)
    if "{{" in rest:
        n = rest.index("{{")
        raise BuildError(f"leftover placeholder near: {rest[n : n + 80]!r}")
    # Checked on the template, so source code containing {{ never trips it.
    return PLACEHOLDER.sub(substitute, template), sources


def build(src, out, repo_root, rev, scope="", base=None, result=None):
    src, out, repo = pathlib.Path(src), pathlib.Path(out), Repo(repo_root)
    page, sources = build_page((src / "template.html").read_text(), repo, rev)
    other = src / "other_sources.json"
    evidence = {
        "generated": datetime.date.today().isoformat(),
        "repository": str(pathlib.Path(repo_root).resolve()),
        "scope": scope,
        "base": repo.full(base or rev),
        "result": repo.full(result) if result else None,
        "sources": sources,
        "other_sources": json.loads(other.read_text()) if other.exists() else [],
    }
    out.write_text(page)
    (src / "page.html").write_text(page)
    (src / "evidence.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n")
    return sources


def self_test(golden_repo=None):
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp) / "repo"
        root.mkdir()
        git = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        f = root / "a.rs"
        f.write_text("fn one() {\n    let x = 1;\n    Ok(x)\n}\nfn two() {\n    let x = 2;\n    Ok(x)\n}\n")
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "v1")
        v1 = git("rev-parse", "HEAD")
        f.write_text("// header\n" + f.read_text())
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "v2")
        repo = Repo(root)

        def page(t, rev="HEAD"):
            return build_page(t, repo, rev)[0]

        def fails(t, needle):
            try:
                page(t)
            except BuildError as e:
                assert needle in str(e), f"{t}: {e}"
            else:
                raise AssertionError(f"{t} should fail")

        assert page("{{ref:a.rs|fn two()|Ok(x)}}") == "a.rs:6–8", "unique match"
        assert page("{{ref:a.rs|fn one}}") == "a.rs:2", "single-line ref"
        assert page("{{excerpt:a.rs|fn one|}}}") == '<pre><span class="ln">2</span>fn one() {\n<span class="ln">3</span>    let x = 1;\n<span class="ln">4</span>    Ok(x)\n<span class="ln">5</span>}</pre>', "excerpt"
        fails("{{ref:a.rs|let x}}", "matches 2 lines")
        fails("{{ref:a.rs|fn one|nowhere}}", "no line after 2")
        fails("{{ref:a.rs|fn two()|fn one}}", "no line after 6")
        assert page("{{ref:a.rs|fn two>let x|Ok}}") == "a.rs:7–8", "scope prefix"
        assert page("{{ref:a.rs|fn one|let x>}}}") == "a.rs:2–5", "scoped end"
        fails("{{ref:a.rs|fn two|let x>fn one}}", "no line after 7")
        assert page(f"{{{{ref:a.rs@{v1}|fn two>let x}}}}") == "a.rs:6", "@rev override"
        assert page("{{ref:a.rs|fn two>let x}}", rev=v1) == "a.rs:6", "default rev"
        fails("{{nope:a.rs|x}}", "leftover placeholder")
        fails("{{ref:a.rs|fn one<T>}}", "empty scope part")
        f.write_text(f.read_text() + "fn three<T>(t: T) {}\nlet s = format!(\"{{\");\n")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "v3")
        repo = Repo(root)
        fails("{{ref:a.rs|fn three<T>(t}}", "also matches literally")
        assert page("{{ref:a.rs|fn three<T\\>(t}}") == "a.rs:10", "escaped >"
        assert "format!(&quot;{{&quot;)" in page("{{excerpt:a.rs|fn three|let s}}"), "code with {{ is not a leftover"
        assert split_escaped("a -> b => c>d", ">") == ["a -> b => c", "d"], "arrows stay literal"
        assert split_escaped(r"a\|b|c\>d>e", "|") == ["a|b", r"c\>d>e"]
        assert split_escaped(r"c\>d>e", ">") == ["c>d", "e"]
        print("build.py self-test: ok")

    if golden_repo:
        g = Repo(golden_repo)
        t = "{{excerpt:src/lib.rs|let mut layout_guard = self.layout.write()|Ok(outcome)}}"
        for rev, want in (("1d63395", [1179, 1201]), ("1d0abb2", [1179, 1211])):
            got = build_page(t, g, rev)[1][0]["lines"]
            assert got == want, f"golden at {rev}: {got} != {want}"
        print("build.py golden: ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("src", nargs="?")
    p.add_argument("out", nargs="?")
    p.add_argument("--repo")
    p.add_argument("--rev")
    p.add_argument("--scope", default="")
    p.add_argument("--base")
    p.add_argument("--result")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        return self_test(a.repo)
    if not (a.src and a.out and a.repo and a.rev):
        p.error("<src-dir>, <out.html>, --repo and --rev are required")
    try:
        sources = build(a.src, a.out, a.repo, a.rev, a.scope, a.base, a.result)
    except BuildError as e:
        sys.exit(f"build failed: {e}")
    print(f"ok {a.out} ({len(sources)} sources)")


if __name__ == "__main__":
    main()
