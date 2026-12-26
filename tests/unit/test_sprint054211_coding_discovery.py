"""Read-only discovery with simulated official metadata and owned Docker instances."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import httpx

from ghde_labs.application.coding_discovery import CodingDiscovery
from ghde_labs.cli import main
from ghde_labs.learning.evaluation.registry import EVALUATORS
from ghde_labs.learning.juice_shop_coding import normalize_catalogue
from ghde_labs.models import SessionState
from ghde_labs.validation import ValidationError
import test_sprint052_collectors as fixture


def challenge(key, **extra):
    return {'key': key, 'name': 'Example ' + key, 'category': 'Example',
            'difficulty': 2, 'solved': False, 'hint': 'do not export',
            'hasCodingChallenge': True, 'codingChallengeStatus': 0, **extra}


VERSION = {'version': '20.2.0'}
CLASSIC = {'status': 'success', 'data': [
    challenge('a', solved=True, codingChallengeStatus=1), challenge('b', disabledEnv='Docker'),
    challenge('c', disabledEnv={'unexpected': True}, codingChallengeStatus=2),
    challenge('classic-only', hasCodingChallenge=False),
]}


class NormalizationTests(unittest.TestCase):
    def test_metadata_only_normalized_and_separate_from_classic_rating(self):
        result = normalize_catalogue(VERSION, CLASSIC)
        self.assertEqual(result['application_version'], '20.2.0')
        self.assertEqual(result['schema_version'], 2)
        self.assertEqual(result['catalogue_source'], 'challenge_metadata_hasCodingChallenge')
        self.assertEqual(result['compatibility'], 'observed_schema_20_2_0')
        self.assertEqual(result['catalogue_status'], 'catalogue_readable')
        self.assertEqual(result['summary'], {'classic_count': 4, 'coding_count': 3,
                                             'listed': 1, 'disabled': 1, 'unknown': 1,
                                             'raw_status_readable': 3, 'raw_status_unknown': 0})
        self.assertEqual([r['id'] for r in result['items']], ['a', 'b', 'c'])
        self.assertEqual([r['availability'] for r in result['items']], ['listed', 'disabled', 'unknown'])
        self.assertEqual([r['raw_coding_status'] for r in result['items']], [1, 0, 2])
        self.assertEqual(result['items'][0]['stages'], [{'id': 'find_it', 'difficulty': None},
                                                        {'id': 'fix_it', 'difficulty': None}])
        self.assertFalse(result['assessment_available'])
        self.assertEqual(result['stage_status_source'], 'unverified')
        self.assertEqual(result['coding_enabled'], 'unknown')
        self.assertNotIn('do not export', json.dumps(result))
        self.assertNotIn('solved', result['items'][0])
        self.assertTrue(EVALUATORS['juice_shop_coding'].assessment_block_reason)

    def test_empty_is_not_failure_or_enabled(self):
        result = normalize_catalogue(VERSION, {'status': 'success', 'data': [challenge('a', hasCodingChallenge=False)]})
        self.assertEqual(result['catalogue_status'], 'empty_catalogue')
        self.assertEqual(result['items'], [])
        self.assertFalse(result['assessment_available'])

    def test_reject_incompatible_version_and_catalogue(self):
        for v in (None, {'version': True}, {'version': 'latest'}, {'version': 'x'*200}):
            with self.subTest(version=v), self.assertRaises(ValidationError):
                normalize_catalogue(v, CLASSIC)
        for value in (None, 0, 1, 'true', [], {}):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                normalize_catalogue(VERSION, {'status': 'success', 'data': [challenge('a', hasCodingChallenge=value)]})
        missing = challenge('a')
        del missing['hasCodingChallenge']
        for data in ([], [missing], [challenge('a'), challenge('a')]):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                normalize_catalogue(VERSION, {'status': 'success', 'data': data})

    def test_observed_catalogue_shape_without_private_runtime_content(self):
        # Synthetic replay of aggregate characteristics seen on 20.2.0.
        data = [challenge(f'example-{i}', hasCodingChallenge=i < 35,
                          codingChallengeStatus=2 if i == 0 else 0,
                          disabledEnv='Docker' if i == 1 else None)
                for i in range(116)]
        result = normalize_catalogue(VERSION, {'status': 'success', 'data': data})
        self.assertEqual(result['summary'], {'classic_count': 116, 'coding_count': 35,
                                             'listed': 34, 'disabled': 1, 'unknown': 0,
                                             'raw_status_readable': 35, 'raw_status_unknown': 0})
        self.assertEqual(sum(r['raw_coding_status'] == 2 for r in result['items']), 1)

    def test_status_is_opaque_and_unknown_is_not_zero(self):
        for code in (None, True, '1', -1, [], 2147483648):
            with self.subTest(code=code):
                result = normalize_catalogue(VERSION, {'status': 'success', 'data': [challenge('a', codingChallengeStatus=code)]})
                self.assertIsNone(result['items'][0]['raw_coding_status'])
                self.assertEqual(result['summary']['raw_status_unknown'], 1)
                self.assertFalse(result['assessment_available'])
        result = normalize_catalogue({'version': '21.0.0'}, {'status': 'success', 'data': [challenge('a', codingChallengeStatus=9)]})
        self.assertEqual(result['items'][0]['raw_coding_status'], 9)
        self.assertEqual(result['compatibility'], 'structural_only')
        self.assertFalse(result['assessment_available'])


class DiscoveryTests(unittest.TestCase):
    setUp = fixture.CollectorTests.setUp

    def configure_metadata(self):
        original = self.docker.runner
        self.restart = False
        self.image = 'sha256:' + '1'*64
        self.documents = {
            '/rest/admin/application-version': VERSION,
            '/api/Challenges': CLASSIC,
        }
        self.requests = []
        self.status = 200
        self.expected_port = 45678

        def runner(args, cwd, **kwargs):
            raw = original(args, cwd, **kwargs)
            if args[:3] == ['docker', 'container', 'inspect']:
                info = json.loads(raw)
                info[0]['Image'] = self.image
                if info[0]['Id'] == self.docker.sessions[(fixture.project_name(self.b), 'juice-shop')]:
                    info[0]['NetworkSettings']['Ports']['3000/tcp'][0]['HostPort'] = '45679'
                info[0]['State']['StartedAt'] = 'later' if self.restart and len(self.requests) == 2 else 'initial'
                return json.dumps(info)
            return raw

        def client(**kwargs):
            self.assertFalse(kwargs['trust_env'])
            self.assertFalse(kwargs['follow_redirects'])

            def handle(req):
                self.requests.append(req)
                self.assertEqual(req.method, 'GET')
                self.assertEqual(req.url.host, '127.0.0.1')
                self.assertEqual(req.url.port, self.expected_port)
                payload = self.documents[req.url.path]
                body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                return httpx.Response(self.status, stream=httpx.ByteStream(body))
            return httpx.Client(transport=httpx.MockTransport(handle), **kwargs)

        self.docker.runner = runner
        self.runtime.client_factory = client
        self.discovery = CodingDiscovery(self.repo, self.runtime)

    def test_cli_real_adapter_no_pedagogical_mutation_and_two_sessions(self):
        self.configure_metadata()
        before = self.engine.detail(self.attempt)
        before_sessions = self.repo.list_sessions()
        with patch('ghde_labs.wiring.build_collection_engine', return_value=self.collector), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['--root', str(self.root), 'learning', 'coding-discover', self.a.id]), 0)
        first = json.loads(out.getvalue())
        self.assertEqual(first['session_id'], self.a.id)
        self.assertEqual(first['image_id'], self.image)
        self.assertEqual(first['container_id'], self.docker.sessions[(fixture.project_name(self.a), 'juice-shop')])
        self.documents['/api/Challenges'] = {'status': 'success', 'data': [challenge('b', codingChallengeStatus=2), challenge('classic-only', hasCodingChallenge=False)]}
        self.expected_port = 45679
        second = self.discovery.discover(self.b.id)
        self.assertEqual(second['session_id'], self.b.id)
        self.assertNotEqual(first['container_id'], second['container_id'])
        self.assertEqual(second['summary']['coding_count'], 1)
        self.assertEqual(second['items'][0]['raw_coding_status'], 2)
        self.assertEqual(first['summary']['coding_count'], 3)
        self.assertEqual(self.engine.detail(self.attempt), before)
        self.assertEqual(self.repo.list_sessions(), before_sessions)
        self.assertEqual(self.engine.list_attempts(self.b.id), [])
        self.assertEqual([r.url.path for r in self.requests], list(self.documents)*2)
        self.assertEqual(self.docker.commands, [])

    def test_wrong_owner_remote_and_public_endpoint_rejected_before_http(self):
        self.configure_metadata()
        for kind in ('wrong_owner', 'remote', 'public'):
            self.docker.wrong_owner = kind == 'wrong_owner'
            self.docker.remote = kind == 'remote'
            self.docker.bind = '0.0.0.0' if kind == 'public' else '127.0.0.1'
            with self.subTest(kind=kind), self.assertRaises(ValidationError):
                self.discovery.discover(self.a.id)
        self.assertEqual(self.requests, [])

    def test_stopped_withdrawn_unknown_and_lock_rejected(self):
        self.configure_metadata()
        with self.repo.operation_lock(), self.assertRaises(ValidationError):
            self.discovery.discover(self.a.id)
        with patch.object(self.repo, 'withdrawn_ids', return_value={self.a.id}), self.assertRaises(ValidationError):
            self.discovery.discover(self.a.id)
        with self.assertRaises(ValidationError):
            self.discovery.discover('unknown')
        self.repo.update_session(self.a.id, SessionState.STOPPED, {})
        with self.assertRaises(ValidationError):
            self.discovery.discover(self.a.id)
        self.assertEqual(self.requests, [])

    def test_restart_during_read_rejected(self):
        self.configure_metadata()
        self.restart = True
        with self.assertRaisesRegex(ValidationError, 'runtime changed'):
            self.discovery.discover(self.a.id)
        self.assertEqual(len(self.requests), 2)

    def test_html_catalogue_refused_no_fallback_or_mutation(self):
        self.configure_metadata()
        self.documents['/api/Challenges'] = b'<!DOCTYPE html><html></html>'
        with self.assertRaisesRegex(ValidationError, r'Coding discovery \(classic\)'):
            self.discovery.discover(self.a.id)
        self.assertEqual([r.url.path for r in self.requests], list(self.documents))
        self.assertEqual(self.engine.list_attempts(self.b.id), [])

    def test_image_identity_invalid_rejected(self):
        self.configure_metadata()
        self.image = 'latest'
        with self.assertRaisesRegex(ValidationError, 'image identity'):
            self.discovery.discover(self.a.id)
        self.assertEqual(self.requests, [])

    def test_redirect_http_error_invalid_and_duplicate_json_rejected(self):
        self.configure_metadata()
        for status, payload in ((302, VERSION), (404, VERSION), (200, b'not json'),
                                (200, b'{"version":"19.0.0","version":"18.0.0"}'),
                                (200, b'x'*(1024*1024+1))):
            self.status = status
            self.documents['/rest/admin/application-version'] = payload
            with self.subTest(status=status), self.assertRaises(ValidationError):
                self.discovery.discover(self.a.id)


if __name__ == '__main__':
    unittest.main()
