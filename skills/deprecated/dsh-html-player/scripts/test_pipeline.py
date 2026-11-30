"""Run with python3 -m unittest discover -s scripts. Uses temporary files and a tiny git fixture."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from render import assemble, render
from validate import validate

TEMPLATE = '<!doctype html><html><head><title>{{TITLE}}</title></head><body><header>{{TITLE}} {{PROJECT}}</header>{{LESSONS}}<script>(()=>{ {{EXTRA_SCRIPT}} })();</script></body></html>'
LESSONS = '<section class="lesson" id="one" data-title="First"><h1>One</h1><p data-read>{{TITLE}} &lt;img src=x&gt;</p></section><section class="lesson" id="two" data-title="Second"><h1>Two</h1></section>'
PREVIEW = '<details class="source-preview" data-source="source.md#L1-L1"><summary>Source</summary><article class="markdown-preview">old</article><pre class="source-markdown" hidden data-copy-ignore>old</pre></details>'


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'template.html').write_text(TEMPLATE)
        (self.root/'lessons.html').write_text(LESSONS)
        self.args = dict(title='<title &>', project='A&B', lessons=self.root/'lessons.html', extra=None,
                         out=self.root/'lesson.html', template=self.root/'template.html', repo_root=self.root,
                         rev=None, base_rev=None, scope='test', change_note=None, refresh_evidence=False, allow_unverified=False)

    def build(self, **kwargs):
        with redirect_stdout(io.StringIO()):
            return render(argparse.Namespace(**(self.args | kwargs)))

    def test_literal_tokens_escaping_and_reproduction(self):
        path = self.build(); page = path.read_text()
        self.assertIn('&lt;title &amp;&gt;', page); self.assertIn('A&amp;B', page)
        self.assertIn('<p data-read>{{TITLE}}', page)
        self.assertEqual(validate(path, self.root), ([], []))
        self.assertEqual(self.build().name, 'lesson-v2.html')
        with self.assertRaisesRegex(ValueError, 'Missing template'): assemble('{{TITLE}}', '', '', '')

    def test_snapshot_survives_source_changes_and_revision_edit(self):
        (self.root/'source.md').write_text('old\n')
        (self.root/'lessons.html').write_text(LESSONS + PREVIEW)
        first = self.build(); (self.root/'source.md').write_text('new\n')
        self.assertEqual(validate(first, self.root), ([], []))
        saved = first.parent/'src'/first.stem/'lessons.html'
        saved.write_text(saved.read_text().replace('<h1>One', '<h1>Edited'))
        revised = self.build(lessons=saved, template=None)
        self.assertEqual(validate(revised, self.root), ([], []))
        saved.write_text(saved.read_text().replace('>old</pre>', '>forged</pre>'))
        with self.assertRaisesRegex(ValueError, 'Changed source excerpt'): self.build(lessons=saved)

    def test_bad_structure_assets_and_js(self):
        for bad, expected in [('<div id="one"></div>', 'Duplicate ID'), ('<a href="#missing">x</a>', 'Missing internal'),
                              ('<img src="https://example.com/x">', 'Non-inline'), ('<div>', 'Unclosed'),
                              ('<p data-read><span data-read>x</span></p>', 'Nested data-read')]:
            with self.subTest(expected=expected):
                (self.root/'lessons.html').write_text(LESSONS + bad)
                if expected == 'Missing internal':
                    path = self.build()
                    self.assertTrue(any(expected in e for e in validate(path, self.root)[0]))
                else:
                    bad_out = self.root / 'bad.html'
                    with self.assertRaisesRegex(ValueError, expected): self.build(out=bad_out)
                    self.assertFalse(bad_out.exists())
        (self.root/'lessons.html').write_text(LESSONS)
        extra = self.root/'extra.js'; extra.write_text('const invalid = ;')
        self.assertTrue(any('JavaScript syntax' in e for e in validate(self.build(extra=extra), self.root)[0]))

    def test_component_archive_and_idempotent_revision(self):
        first = self.build(components=True)
        self.assertEqual(validate(first, self.root), ([], []))
        saved = first.parent/'src'/first.stem/'lessons.html'
        revised = self.build(lessons=saved, template=None, components=True)
        page = revised.read_text()
        self.assertEqual(page.count('data-ed-component-styles'), 1)
        self.assertEqual(page.count('// ed-component-runtime-v1:'), 1)
        self.assertEqual(validate(revised, self.root), ([], []))

    def test_source_mismatch_and_explicit_migration_limit(self):
        (self.root/'lessons.html').write_text(LESSONS + PREVIEW)
        (self.root/'source.md').write_text('wrong\n')
        with self.assertRaisesRegex(ValueError, 'differs'): self.build()
        path = self.build(allow_unverified=True)
        errors, warnings = validate(path, self.root)
        self.assertEqual(errors, []); self.assertTrue(warnings)

    def test_committed_evidence_ignores_working_tree(self):
        def git(*args):
            return subprocess.check_output(['git', '-C', str(self.root), *args], text=True, stderr=subprocess.DEVNULL).strip()
        git('init'); git('config', 'user.email', 'test@example.invalid'); git('config', 'user.name', 'Test')
        (self.root/'source.md').write_text('old\n'); git('add', 'source.md'); git('commit', '-m', 'fixture')
        rev = git('rev-parse', 'HEAD')
        (self.root/'lessons.html').write_text(LESSONS + PREVIEW)
        (self.root/'source.md').write_text('new\n')
        path = self.build(rev=rev)
        self.assertEqual(validate(path, self.root, rev), ([], []))
        metadata = path.parent/'src'/path.stem/'metadata.json'
        value = json.loads(metadata.read_text()); value['evidence'][0]['excerpt'] = 'forged'
        metadata.write_text(json.dumps(value))
        self.assertTrue(any('fingerprint' in e for e in validate(path, self.root)[0]))


if __name__ == '__main__': unittest.main()
