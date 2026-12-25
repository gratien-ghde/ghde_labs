"""The two presentation adapters share a catalogue but not their preferences."""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from ghde_labs.application.ports import RuntimeSnapshot
from ghde_labs.infrastructure.adapters.docker_runtime import DockerRuntimeAdapter
from ghde_labs.web.app import create_app
from ghde_labs.web.i18n import messages
from ghde_labs.web.participant_app import create_participant_app
from ghde_labs.wiring import build_dashboard_queries

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / 'src/ghde_labs/web'


class LocaleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        for folder in ('schemas', 'labs', 'config'):
            shutil.copytree(ROOT / folder, root / folder)
        self.admin = TestClient(create_app(build_dashboard_queries(root)), base_url='http://localhost')
        mock = SimpleNamespace(deployment=SimpleNamespace(hostname='localhost', gateway=False))
        self.portal = TestClient(create_participant_app(mock), base_url='http://localhost')
        self.addCleanup(self.admin.close)
        self.addCleanup(self.portal.close)

    def test_catalog_integrity(self):
        all_messages = messages()
        for key, entry in all_messages.items():
            self.assertEqual(set(entry), {'fr', 'en'}, key)
            self.assertTrue(all(isinstance(s, str) and s for s in entry.values()), key)
            self.assertEqual(sorted(re.findall(r'⟦\d+⟧', entry['fr'])),
                             sorted(re.findall(r'⟦\d+⟧', entry['en'])), key)
        for path in [*WEB.glob('templates/*.html'), *WEB.glob('static/js/*.js'),
                     *WEB.glob('static/participant/*.js')]:
            for key in re.findall(r'(?:tr|ghdeT)\(["\'](ui\.[^"\']+)["\']',
                                  path.read_text(encoding='utf-8')):
                self.assertIn(key, all_messages, path.name)

    def test_dashboard_defaults_switch_and_api_invariance(self):
        snapshot = RuntimeSnapshot(False, None, False, (), '2026-12-24T00:00:00+00:00', 'test')
        with patch.object(DockerRuntimeAdapter, 'snapshot', return_value=snapshot):
            fr = self.admin.get('/')
            api_fr = self.admin.get('/api/v1/overview').json()
            self.assertIn('<html lang="fr"', fr.text)
            self.assertIn('Vue d’ensemble', fr.text)
            self.assertIn('Langue', fr.text)
            self.admin.cookies.set('ghde_dashboard_locale', 'en', path='/')
            en = self.admin.get('/')
            self.assertIn('<html lang="en"', en.text)
            self.assertIn('Overview', en.text)
            self.assertIn('Language', en.text)
            self.assertIn('value="en" selected', en.text)
            self.assertEqual(api_fr, self.admin.get('/api/v1/overview').json())
            for path in ('/labs', '/groups', '/sessions', '/participant-access', '/learning', '/messages'):
                self.assertIn('<html lang="en"', self.admin.get(path).text, path)
            self.admin.cookies.set('ghde_dashboard_locale', '<invalid>', path='/')
            self.assertIn('<html lang="fr"', self.admin.get('/').text)

    def test_session_preferences_are_independent(self):
        a, b = str(uuid4()), str(uuid4())
        pa, pb = f'/participant/s/{a}/', f'/participant/s/{b}/'
        self.portal.cookies.set('ghde_dashboard_locale', 'en', path='/')
        self.assertIn('<html lang="fr"', self.portal.get(pa).text)
        self.portal.cookies.set('ghde_participant_locale_' + a.replace('-', ''), 'en', path=pa)
        en = self.portal.get(pa)
        self.assertIn('<html lang="en"', en.text)
        self.assertIn('My files', en.text)
        self.assertIn('Learning pathway', en.text)
        self.assertIn('Evaluation', en.text)
        self.assertIn(f'data-locale-path="{pa}"', en.text)
        self.assertIn('<html lang="fr"', self.portal.get(pb).text)
        self.assertIn('<html lang="fr"', self.portal.get('/participant/').text)
        self.assertIn('Mes fichiers', self.portal.get(pb).text)

    def test_shared_script_and_csp(self):
        admin = self.admin.get('/i18n/messages.js')
        portal = self.portal.get('/participant/i18n/messages.js')
        self.assertEqual(admin.status_code, 200)
        self.assertEqual(admin.content, portal.content)
        self.assertEqual(json.loads(admin.text.removeprefix('window.GHDEMessages = ').removesuffix(';')), messages())
        for client, url in ((self.admin, '/static/i18n/locale.js'), (self.portal, '/participant/i18n-static/locale.js')):
            result = client.get(url)
            self.assertEqual(result.status_code, 200)
            self.assertIn("script-src 'self'", result.headers['content-security-policy'])
        self.assertEqual(self.portal.get('/api/v1/sessions').status_code, 404)


if __name__ == '__main__':
    unittest.main()
