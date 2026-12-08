"""Offline regression checks: python3 scripts/test-audit-indexing.py."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from email.message import Message

spec = importlib.util.spec_from_file_location('audit', Path(__file__).with_name('audit-indexing.py'))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def test_zip_detail_and_overview(self):
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / 'export.zip'
            with zipfile.ZipFile(filename, 'w') as archive:
                archive.writestr('Chart.csv', 'Date,Pages\n2026-12-08,1')
                archive.writestr('Table.csv', '\ufeffURL,Last crawled\nhttps://example.com/a,2026-12-08')
            self.assertEqual(audit.exported_urls(filename), {'https://example.com/a'})
            with zipfile.ZipFile(filename, 'w') as archive:
                archive.writestr('Chart.csv', 'Date,Pages\n2026-12-08,1')
            with self.assertRaisesRegex(ValueError, 'issue detail'):
                audit.exported_urls(filename)

    def test_googlebot_groups_wildcards_and_allow_precedence(self):
        body = b'''User-agent: *
Disallow: /
User-agent: Googlebot
Disallow: /private/*
Allow: /private/public$
User-agent: Googlebot
Disallow: /secret
'''
        with patch.object(audit, 'fetch', return_value=(200, '', {}, body, [])):
            rules = audit.robots_rules('https://example.com', 1)
        for path, allowed in [('/index', True), ('/private/a', False),
                              ('/private/public', True), ('/private/public/a', False),
                              ('/secret', False)]:
            self.assertEqual(audit.robots_allowed('https://example.com'+path, rules), allowed)
        self.assertTrue(audit.robots_allowed('https://example.com/a', [('allow','/a'),('disallow','/a')]))

    def test_robots_http_failures(self):
        for status in (403, 404):
            with patch.object(audit, 'fetch', return_value=(status, '', {}, b'', [])):
                self.assertEqual(audit.robots_rules('https://example.com', 1), [])
        for status in (429, 503):
            with patch.object(audit, 'fetch', return_value=(status, '', {}, b'', [])):
                with self.assertRaises(ValueError): audit.robots_rules('https://example.com', 1)

    def test_html_signals_and_robots(self):
        headers = Message(); headers['Content-Type'] = 'text/html'
        url = 'https://example.com/a'
        body = b'<link rel="canonical" href="https://example.com/other"><meta name="robots" content="noindex">'
        with patch.object(audit, 'fetch', return_value=(200, url, headers, body, [])):
            result = audit.audit(url, True, 1, {'https://example.com': [('disallow', '/a')]})
        self.assertIn('canonical differs from final URL', result['issues'])
        self.assertIn('indexing blocked by noindex directive', result['issues'])
        self.assertTrue(any('blocked by robots.txt' in issue for issue in result['issues']))


if __name__ == '__main__':
    unittest.main()
