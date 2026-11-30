#!/usr/bin/env python3
"""Render authored lessons without regenerating the player; archive reproducible inputs."""
import argparse
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import webbrowser

TOKENS = re.compile(r'\{\{(TITLE|PROJECT|LESSONS|EXTRA_SCRIPT)\}\}')


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def assemble(template, title, project, lessons, extra=''):
    values = dict(TITLE=html.escape(title), PROJECT=html.escape(project),
                  LESSONS=lessons, EXTRA_SCRIPT=extra)
    missing = values.keys() - set(TOKENS.findall(template))
    if missing:
        raise ValueError('Missing template placeholders: ' + ', '.join(sorted(missing)))
    return TOKENS.sub(lambda m: values[m[1]], template)


def pointer(value):
    match = re.fullmatch(r'(.+?)(?:#L(\d+)-L(\d+)|, lines (\d+)[–-](\d+))', value)
    if not match:
        raise ValueError('Expected path#Lstart-Lend: ' + value)
    return match[1], int(match[2] or match[4]), int(match[3] or match[5])


def passage(root, path, start, end, rev=None):
    p = Path(path)
    if start < 1 or end < start:
        raise ValueError('Invalid line range')
    if rev:
        relative = p.relative_to(root) if p.is_absolute() else p
        if '..' in relative.parts:
            raise ValueError('Revision path must stay within repository')
        text = subprocess.check_output(['git', '-C', str(root), 'show', f'{rev}:{relative.as_posix()}'], text=True)
    else:
        text = (p if p.is_absolute() else root / p).read_text()
    lines = text.splitlines()
    if end > len(lines):
        raise ValueError(f'Line {end} exceeds {path} ({len(lines)} lines)')
    return '\n'.join(lines[start - 1:end]).strip()


def render(args):
    from validate import Document
    lessons_path = args.lessons.resolve()
    prior_path = lessons_path.parent / 'metadata.json'
    prior = json.loads(prior_path.read_text()) if prior_path.exists() else {}
    template_path = args.template or (lessons_path.parent / 'template.html' if prior else Path(__file__).resolve().parents[1] / 'assets/lesson-template.html')
    template = template_path.read_text()
    lessons = lessons_path.read_text()
    extra_path = args.extra or (lessons_path.parent / 'extra.js' if prior else None)
    extra = extra_path.read_text() if extra_path and extra_path.exists() else ''
    if args.extra and not args.extra.exists():
        raise ValueError('Extra script does not exist')
    title = args.title if args.title is not None else prior.get('title')
    project = args.project if args.project is not None else prior.get('project')
    if not title or not project:
        raise ValueError('Supply --title and --project for a new lesson')
    root = (args.repo_root or Path(prior.get('repo_root', Path.cwd()))).resolve()
    rev = args.rev if args.refresh_evidence else prior.get('revision', args.rev)
    if args.rev and prior and not args.refresh_evidence and args.rev != prior.get('revision'):
        raise ValueError('Use --refresh-evidence to change the explained revision')
    if rev:
        rev = subprocess.check_output(['git', '-C', str(root), 'rev-parse', '--verify', rev + '^{commit}'], text=True).strip()
    now = datetime.now(timezone.utc).isoformat()
    doc = Document(); doc.feed(lessons); doc.close()
    evidence = []
    old = {e['pointer']: e for e in prior.get('evidence', [])}
    for preview in doc.previews:
        ref, excerpt = preview['source'], preview['raw'].strip()
        path, start, end = pointer(ref)
        if ref in old and not args.refresh_evidence:
            record = old[ref]
            if digest(record['excerpt']) != record['sha256']:
                raise ValueError('Saved evidence fingerprint mismatch')
            if record['excerpt'] != excerpt:
                raise ValueError('Changed source excerpt: use --refresh-evidence and describe the correction')
        else:
            p = Path(path)
            in_repo = not p.is_absolute() or p.is_relative_to(root)
            source_rev = rev if in_repo else None
            record = dict(pointer=ref, excerpt=excerpt, sha256=digest(excerpt), captured_at=now,
                          kind='commit' if source_rev else 'snapshot', revision=source_rev)
            try:
                actual = passage(root, path, start, end, source_rev)
                if actual != excerpt:
                    raise ValueError('Embedded excerpt differs from source')
            except (OSError, ValueError, subprocess.CalledProcessError) as error:
                if not args.allow_unverified:
                    raise ValueError(f'{ref}: {error}') from error
                record.update(kind='unverified', limitation=str(error))
        evidence.append(record)
    if getattr(args, 'components', False):
        assets = Path(__file__).resolve().parents[1] / 'assets'
        if 'data-ed-component-styles' not in lessons:
            lessons = '<style data-ed-component-styles>\n' + (assets / 'components.css').read_text() + '</style>\n' + lessons
        if '// ed-component-runtime-v1:' not in extra:
            extra += '\n' + (assets / 'components.js').read_text()
    page = assemble(template, title, project, lessons, extra)
    preflight = Document(); preflight.feed(page); preflight.close()
    if preflight.errors:
        raise ValueError('Render preflight: ' + '; '.join(preflight.errors))
    out = args.out.expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    candidate = out; version = 2
    while candidate.exists() or (candidate.parent / 'src' / candidate.stem).exists():
        candidate = out.with_name(f'{out.stem}-v{version}{out.suffix}'); version += 1
    sources = candidate.parent / 'src' / candidate.stem
    sources.mkdir(parents=True)
    metadata = dict(schema=1, title=title, project=project, created_at=now,
                    content_date=now if args.refresh_evidence else prior.get('content_date', now), repo_root=str(root), revision=rev,
                    base_revision=args.base_rev or prior.get('base_revision'), scope=args.scope or prior.get('scope', 'Explicit lesson scope required in authored orientation'),
                    change_note=args.change_note or '', evidence=evidence,
                    template_sha256=digest(template), artifact_sha256=digest(page))
    try:
        for name, content in [('lessons.html', lessons), ('extra.js', extra), ('template.html', template),
                              ('metadata.json', json.dumps(metadata, indent=2) + '\n')]:
            (sources / name).write_text(content)
        with candidate.open('x') as handle:
            handle.write(page)
    except Exception:
        shutil.rmtree(sources)
        raise
    print(candidate)
    return candidate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('title', 'project', 'rev', 'base-rev', 'scope', 'change-note'):
        p.add_argument('--' + name)
    for name in ('lessons', 'extra', 'out', 'template', 'repo-root'):
        p.add_argument('--' + name, type=Path, required=name in ('lessons', 'out'))
    p.add_argument('--components', action='store_true', help='Inline the selected visual component styles and event-trace runtime')
    p.add_argument('--validate', action='store_true', help='Run mechanical validation after rendering')
    p.add_argument('--open', action='store_true', help='Validate, then open the final artifact')
    p.add_argument('--refresh-evidence', action='store_true', help='Explicitly recapture source evidence; describe changed claims with --change-note')
    p.add_argument('--allow-unverified', action='store_true', help='Migration only: retain historical excerpts with explicit limitations')
    args = p.parse_args()
    if args.refresh_evidence and not args.change_note:
        p.error('--refresh-evidence requires --change-note')
    try:
        started = datetime.now(timezone.utc).isoformat()
        command_start = time.perf_counter()
        artifact = render(args)
        durations = {'render_seconds': time.perf_counter() - command_start}
        if args.validate or args.open:
            from validate import validate
            phase_start = time.perf_counter()
            errors, warnings = validate(artifact, (args.repo_root or Path.cwd()).resolve(), args.rev)
            durations['validate_seconds'] = time.perf_counter() - phase_start
            if errors or warnings:
                raise ValueError('Validation: ' + '; '.join(errors + warnings))
            print('Validation passed')
        if args.open:
            phase_start = time.perf_counter()
            if sys.platform == 'darwin':
                subprocess.run(['open', str(artifact)], check=True)
            elif not webbrowser.open(artifact.as_uri()):
                raise ValueError('Platform opener failed')
            durations['open_seconds'] = time.perf_counter() - phase_start
        durations['command_seconds'] = time.perf_counter() - command_start
        timing = dict(started_at=started, ended_at=datetime.now(timezone.utc).isoformat(),
                      durations=durations, scope='Renderer command only; excludes evidence inspection, authoring, visual inspection and agent/service latency')
        artifact.with_suffix('.timing.json').write_text(json.dumps(timing, indent=2) + '\n')
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        p.exit(1, f'ERROR: {error}\n')


if __name__ == '__main__':
    main()
