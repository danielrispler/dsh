#!/usr/bin/env python3
"""Mechanical checks only: teaching accuracy and model faithfulness require review."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import unquote
from render import assemble, digest, passage, pointer

VOID = set('area base br col embed hr img input link meta param source track wbr'.split())


class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []; self.errors = []; self.ids = set(); self.links = []
        self.lessons = []; self.previews = []; self.scripts = []; self.styles = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs); classes = a.get('class', '').split()
        node = dict(tag=tag, attrs=a, text='')
        if a.get('id'):
            if a['id'] in self.ids: self.errors.append('Duplicate ID: ' + a['id'])
            self.ids.add(a['id'])
        if 'data-read' in a and any('data-read' in n['attrs'] for n in self.stack):
            self.errors.append('Nested data-read narrates twice')
        for key in ('src', 'poster', 'srcset'):
            if key in a and not a[key].startswith('data:'):
                self.errors.append('Non-inline asset: ' + a[key])
        if tag == 'link' and a.get('rel') in ('stylesheet', 'icon') and not a.get('href', '').startswith('data:'):
            self.errors.append('Non-inline linked asset')
        if tag in ('iframe', 'object', 'embed', 'base'):
            self.errors.append('Unsupported external/embedded document element: ' + tag)
        if tag in ('use', 'image'):
            value = a.get('href', a.get('xlink:href', ''))
            if value and not value.startswith(('#', 'data:')): self.errors.append('Non-inline SVG asset')
        if tag == 'a' and a.get('href', '').startswith('#'):
            self.links.append(unquote(a['href'][1:]))
        if 'style' in a: self.styles.append(a['style'])
        if tag == 'section' and 'lesson' in classes:
            node['lesson'] = dict(id=a.get('id'), title=a.get('data-title'), headings=0)
            self.lessons.append(node['lesson'])
        if tag == 'h1':
            for parent in reversed(self.stack):
                if 'lesson' in parent:
                    parent['lesson']['headings'] += 1; break
        if 'source-preview' in classes:
            node['preview'] = dict(source=a.get('data-source', ''), raw='', rendered=False, raw_found=False, summary=False)
            self.previews.append(node['preview'])
        for parent in reversed(self.stack):
            if 'preview' in parent:
                preview = parent['preview']
                if tag == 'summary': preview['summary'] = True
                if 'markdown-preview' in classes: preview['rendered'] = True
                if 'source-markdown' in classes:
                    preview['raw_found'] = True; node['raw_target'] = preview
                break
        if tag not in VOID: self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID: self.handle_endtag(tag)

    def handle_data(self, data):
        for node in self.stack:
            if 'raw_target' in node: node['raw_target']['raw'] += data
        if self.stack and self.stack[-1]['tag'] in ('script', 'style'):
            self.stack[-1]['text'] += data

    def handle_endtag(self, tag):
        if tag in VOID: return
        if not self.stack or self.stack[-1]['tag'] != tag:
            self.errors.append('Mismatched closing tag: ' + tag); return
        node = self.stack.pop()
        if tag == 'script' and node['attrs'].get('type', '') in ('', 'text/javascript', 'module'):
            self.scripts.append((node['text'], node['attrs'].get('type') == 'module'))
        if tag == 'style': self.styles.append(node['text'])

    def close(self):
        super().close()
        if self.stack: self.errors.append('Unclosed tags: ' + ', '.join(n['tag'] for n in self.stack))


def validate(artifact, root, rev=None):
    page = artifact.read_text(); doc = Document(); doc.feed(page); doc.close()
    errors = doc.errors; warnings = []
    if len(doc.lessons) < 2: errors.append('Need at least two lesson sections')
    for lesson in doc.lessons:
        if not lesson['id'] or not lesson['title'] or lesson['headings'] != 1:
            errors.append('Each lesson needs ID, data-title, and exactly one h1')
    for link in doc.links:
        if link and link not in doc.ids: errors.append('Missing internal target: ' + link)
    for style in doc.styles:
        if re.search(r'@import\b', style): errors.append('CSS imports are not inline')
        for url in re.findall(r'url\(\s*[\"\']?([^\)\"\']+)', style):
            if not url.startswith(('data:', '#')): errors.append('Non-inline CSS asset: ' + url)
    source_dir = artifact.parent / 'src' / artifact.stem
    meta_path = source_dir / 'metadata.json'
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else None
    records = {e['pointer']: e for e in meta.get('evidence', [])} if meta else {}
    if not meta: errors.append('INCOMPLETE: durable metadata missing')
    else:
        try:
            template = (source_dir / 'template.html').read_text()
            expected = assemble(template, meta['title'], meta['project'], (source_dir / 'lessons.html').read_text(), (source_dir / 'extra.js').read_text())
            if expected != page: errors.append('Artifact differs from durable rendering inputs')
            if digest(template) != meta['template_sha256'] or digest(page) != meta['artifact_sha256']:
                errors.append('Artifact/template fingerprint mismatch')
        except (OSError, KeyError, ValueError) as error: errors.append('Reproduction failed: ' + str(error))
    for preview in doc.previews:
        ref = preview['source']; excerpt = preview['raw'].strip()
        if not all(preview[k] for k in ('summary', 'rendered', 'raw_found')):
            errors.append('Incomplete source preview: ' + ref)
        try:
            path, start, end = pointer(ref)
            record = records.get(ref)
            if record:
                if digest(record['excerpt']) != record['sha256'] or excerpt != record['excerpt']:
                    raise ValueError('Saved evidence fingerprint/excerpt mismatch')
                kind = record['kind']
                if kind == 'unverified':
                    warnings.append('INCOMPLETE historical evidence: ' + ref + ': ' + record.get('limitation', 'unreconstructed'))
                elif kind == 'commit':
                    if rev:
                        requested = subprocess.check_output(['git', '-C', str(root), 'rev-parse', rev + '^{commit}'], text=True).strip()
                        if requested != record['revision']: raise ValueError('--rev conflicts with recorded revision')
                    if passage(root, path, start, end, record['revision']) != excerpt:
                        raise ValueError('Committed passage differs')
                elif kind == 'snapshot':
                    if not record.get('captured_at'): raise ValueError('Snapshot date missing')
                else: raise ValueError('Unknown evidence kind')
            else:
                errors.append('INCOMPLETE: no archived source evidence: ' + ref)
                if passage(root, path, start, end, rev) != excerpt: raise ValueError('Source passage differs')
        except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
            errors.append(f'{ref}: {error}')
    node = shutil.which('node')
    if not node: errors.append('INCOMPLETE: Node is required for assembled JavaScript syntax checks')
    else:
        for script, module in doc.scripts:
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / ('check.mjs' if module else 'check.js'); path.write_text(script)
                result = subprocess.run([node, '--check', str(path)], capture_output=True, text=True)
                if result.returncode: errors.append('JavaScript syntax: ' + result.stderr.strip())
    return errors, warnings


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('artifact', type=Path); p.add_argument('repo_root', type=Path); p.add_argument('--rev')
    args = p.parse_args()
    try:
        errors, warnings = validate(args.artifact.resolve(), args.repo_root.resolve(), args.rev)
    except (OSError, ValueError, KeyError) as error:
        p.exit(1, f'ERROR: {error}\n')
    for error in errors: print('ERROR:', error)
    for warning in warnings: print(warning)
    print('FAILED' if errors else 'STRUCTURE OK; EVIDENCE INCOMPLETE' if warnings else 'OK (mechanical checks; teaching quality reviewed separately)')
    raise SystemExit(1 if errors else 2 if warnings else 0)


if __name__ == '__main__': main()
