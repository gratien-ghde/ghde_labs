"""Presentation terminology must not change existing UI/manifest contracts."""
from pathlib import Path
import unittest
import re
from ghde_labs.web.i18n import messages

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / 'src/ghde_labs/web'


class VocabularyTests(unittest.TestCase):
    def test_collection_profile_keeps_legacy_identifiers(self):
        page = re.sub(r'\{\{ tr\("([^"]+)"\) \}\}', lambda m: messages()[m[1]]['en'], (WEB / 'templates/learning.html').read_text(encoding='utf-8'))
        js = (WEB / 'static/js/learning.js').read_text(encoding='utf-8')
        self.assertIn('Collection profile<select id="learning-exercise"', page)
        self.assertIn('id="learning-collect"', page)
        self.assertIn('Run collection', page)
        self.assertIn('Collection history (', js)
        self.assertIn('a.exercise_id', js)
        self.assertIn('a.attempt_number', js)

    def test_tracking_grade_and_manual_coverage_distinct(self):
        page = re.sub(r'\{\{ tr\("([^"]+)"\) \}\}', lambda m: messages()[m[1]]['en'], (WEB / 'templates/learning.html').read_text(encoding='utf-8'))
        js = (WEB / 'static/js/learning.js').read_text(encoding='utf-8')
        portal = (WEB / 'static/participant/portal.js').read_text(encoding='utf-8')
        manual = (WEB / 'static/js/evaluation.js').read_text(encoding='utf-8')
        self.assertIn('Composite tracked progress', page)
        self.assertIn('Composite grade — lab grade', page)
        self.assertIn('criteria assessed', js)
        self.assertIn('challenges solved', js)
        self.assertIn('Criteria assessed:', manual)
        self.assertIn('Progression globale (indicateurs de suivi)', portal)
        self.assertIn('critères évalués', portal)
        self.assertIn('challenges résolus', portal)
        self.assertIn('/learning#progress', (WEB / 'templates/base.html').read_text(encoding='utf-8'))

    def test_legacy_profile_catalogue_contract(self):
        manifest = ROOT / 'labs/GHDE-APPSEC-001/learning.yaml'
        self.assertIn('exercises:', manifest.read_text(encoding='utf-8'))
        self.assertIn('collectors:', manifest.read_text(encoding='utf-8'))
        evaluation = manifest.with_name('evaluation.yaml').read_text(encoding='utf-8')
        self.assertIn('exercise_id:', evaluation)
        self.assertIn('collector_id:', evaluation)
