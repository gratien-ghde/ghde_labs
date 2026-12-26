"""Synthetic metadata only; no challenge content or live solving actions."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

from ghde_labs.application.coding_observations import CodingObservations
from ghde_labs.cli import main
from ghde_labs.learning import coding_observation as model
from ghde_labs.learning.evaluation.registry import EVALUATORS
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError
import test_sprint054211_coding_discovery as discovery_fixture
from test_sprint054211_coding_discovery import challenge
import test_sprint052_collectors as fixture


class ObservationsTests(unittest.TestCase):
    setUp = fixture.CollectorTests.setUp
    configure_metadata = discovery_fixture.DiscoveryTests.configure_metadata

    def setup_service(self):
        self.configure_metadata()
        self.service = CodingObservations(self.engine, self.collector)

    def document(self, *rows):
        return {'status': 'success', 'data': list(rows)}

    def normalized(self, *rows, keys=None, version='20.2.0'):
        return model.normalize_runtime({'container_id': 'a'*64, 'image_id': 'sha256:'+'b'*64,
                                        'version': {'version': version}, 'classic': self.document(*rows)},
                                       self.a, keys)

    def test_states_reference_mapping_missing_disabled_unknown_and_classic_prerequisite(self):
        result = self.normalized(challenge('zero'), challenge('one', codingChallengeStatus=1, solved=True),
                                 challenge('two', codingChallengeStatus=2, solved=True),
                                 challenge('disabled', disabledEnv='Docker', codingChallengeStatus=2),
                                 challenge('unknown', codingChallengeStatus=9),
                                 challenge('bad', codingChallengeStatus=True),
                                 challenge('classic', hasCodingChallenge=False),
                                 challenge('uncertain', disabledEnv={'bad': True}),
                                 keys=['zero', 'one', 'two', 'disabled', 'unknown', 'bad', 'classic', 'absent', 'uncertain'])
        states = {r['id']: tuple(s['state'] for s in r['stages']) for r in result['items']}
        self.assertEqual(states, {'zero': ('unsolved', 'blocked'), 'one': ('solved', 'unsolved'),
                                  'two': ('solved', 'solved'), 'disabled': ('disabled', 'disabled'),
                                  'unknown': ('unknown', 'unknown'), 'bad': ('unknown', 'unknown'),
                                  'classic': ('missing', 'missing'), 'absent': ('missing', 'missing'),
                                  'uncertain': ('unknown', 'unknown')})
        rows = {r['id']: r for r in result['items']}
        self.assertEqual(rows['zero']['default_classic_prerequisite'], 'not_satisfied')
        self.assertEqual(rows['two']['classic_state'], 'solved')
        self.assertEqual(result['classic_prerequisite_configuration'], 'unverified')
        self.assertFalse(result['assessment_available'])
        self.assertNotIn('do not export', json.dumps(result))
        self.assertTrue(EVALUATORS['juice_shop_coding'].assessment_block_reason)
        for stage in ('find_it', 'fix_it'):
            self.assertEqual(sum(result['summary'][stage].values()), 9)
        self.assertTrue(all(s['difficulty'] is None for r in result['items'] for s in r['stages']))

    def test_version_unknown_does_not_guess_and_explicit_empty(self):
        result = self.normalized(challenge('a', codingChallengeStatus=2), version='21.0.0')
        self.assertEqual(result['stage_status_source'], 'unmapped_version')
        self.assertEqual(result['items'][0]['raw_coding_status'], 2)
        self.assertEqual([s['state'] for s in result['items'][0]['stages']], ['unknown', 'unknown'])
        result = self.normalized(challenge('a', hasCodingChallenge=False))
        self.assertEqual(result['items'], [])
        self.assertEqual(result['summary']['catalogue_count'], 0)
        for keys in ([], ['a', 'a'], ['../invalid'], 'a'):
            with self.subTest(keys=keys), self.assertRaises(ValidationError):
                model.selection(keys)

    def test_individual_collection_history_and_export(self):
        self.setup_service()
        before = self.engine.detail(self.attempt)
        before_sessions = self.repo.list_sessions()
        self.documents['/api/Challenges'] = self.document(challenge('a', codingChallengeStatus=0))
        self.assertEqual(self.service.show(self.a.id)['status'], 'not_collected')
        first = self.service.collect([self.a.id])['sessions'][0]
        self.assertEqual(first['status'], 'collected')
        self.documents['/api/Challenges'] = self.document(challenge('a', codingChallengeStatus=2, solved=True))
        second = self.service.collect([self.a.id])['sessions'][0]
        older = self.service.show(self.a.id, first['attempt_id'])
        latest = self.service.show(self.a.id)
        self.assertEqual(older['data']['summary']['find_it']['unsolved'], 1)
        self.assertEqual(latest['data']['summary']['fix_it']['solved'], 1)
        self.assertNotEqual(older['sha256'], latest['sha256'])
        history = self.service.history(self.a.id)['observations']
        self.assertEqual([r['attempt_id'] for r in history], [second['attempt_id'], first['attempt_id']])
        destination = self.root/'coding.json'
        self.service.export(self.a.id, destination)
        self.assertEqual(json.loads(destination.read_bytes()), latest['data'])
        with self.assertRaises(ValidationError):
            self.service.export(self.a.id, destination)
        with self.assertRaises(ValidationError):
            self.service.show(self.b.id, first['attempt_id'])
        with self.assertRaises(ValidationError):
            self.collector.collect(first['attempt_id'])
        with self.assertRaises(ValidationError):
            self.engine.record_assessment(first['attempt_id'], 1)
        self.assertEqual(self.engine.detail(self.attempt), before)
        self.assertEqual(self.repo.list_sessions(), before_sessions)
        self.assertEqual(self.service.history(self.b.id)['observations'], [])
        self.assertEqual(self.docker.commands, [])

    def test_batch_scope_and_partial_failure_not_fallback(self):
        self.setup_service()
        self.documents['/api/Challenges'] = self.document(challenge('a', codingChallengeStatus=2, solved=True))
        original = self.runtime.juice_coding_catalogue
        def runtime(session):
            self.expected_port = 45678 if session.id == self.a.id else 45679
            self.documents['/api/Challenges'] = self.document(challenge('a', codingChallengeStatus=2 if session.id == self.a.id else 0))
            return original(session)
        self.runtime.juice_coding_catalogue = runtime
        result = self.service.collect([self.a.id, self.b.id])
        self.assertEqual(result['status'], 'collected')
        one, two = (self.service.show(s.id) for s in (self.a, self.b))
        self.assertNotEqual(one['data']['container_id'], two['data']['container_id'])
        self.assertEqual(one['data']['summary']['fix_it']['solved'], 1)
        self.assertEqual(two['data']['summary']['fix_it']['blocked'], 1)
        def failed(session):
            if session.id == self.b.id:
                raise ValidationError('Test collection failure')
            return runtime(session)
        self.runtime.juice_coding_catalogue = failed
        result = self.service.collect([self.a.id, self.b.id])
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(self.service.show(self.b.id)['status'], 'failed')
        self.assertIsNone(self.service.show(self.b.id)['data'])
        with self.assertRaises(ValidationError):
            self.service.export(self.b.id, self.root/'failed.json')
        self.assertEqual(self.service.show(self.b.id, two['attempt_id'])['status'], 'collected')
        self.assertEqual([r['status'] for r in self.service.history(self.b.id)['observations']], ['failed', 'collected'])

    def test_preflight_rejects_invalid_batch_before_any_collection(self):
        self.setup_service()
        for ids in ([self.a.id, self.a.id], [self.a.id, 'missing'], []):
            with self.assertRaises(ValidationError):
                self.service.collect(ids)
        self.repo.update_session(self.b.id, SessionState.STOPPED, {})
        with self.assertRaises(ValidationError):
            self.service.collect([self.a.id, self.b.id])
        self.assertEqual(self.requests, [])
        self.assertEqual(self.service.history(self.a.id)['observations'], [])

    def test_integrity_and_deleted_evidence(self):
        self.setup_service()
        result = self.service.collect([self.a.id])['sessions'][0]
        aid = result['artifact_ids'][0]
        blob = self.engine.artifacts._blob(aid)
        blob.write_bytes(b'bad')
        self.assertEqual(self.service.show(self.a.id)['status'], 'unavailable')
        blob.unlink()
        self.assertEqual(self.service.show(self.a.id)['status'], 'unavailable')
        with self.assertRaises(ValidationError):
            self.service.export(self.a.id, self.root/'bad.json')

    def test_cli_collect_show_export_history(self):
        self.setup_service()
        with patch('ghde_labs.wiring.build_collection_engine', return_value=self.collector):
            args = ['--root', str(self.root), 'learning']
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(args+['coding-collect', self.a.id, '--key', 'a']), 0)
                self.assertEqual(main(args+['coding-history', self.a.id]), 0)
                self.assertEqual(main(args+['coding-show', self.a.id]), 0)
                self.assertEqual(main(args+['coding-export', self.a.id, '--output', str(self.root/'cli.json')]), 0)
        self.assertEqual(json.loads((self.root/'cli.json').read_bytes())['selection'], ['a'])
        self.assertEqual(len(self.requests), 2)


if __name__ == '__main__':
    unittest.main()
