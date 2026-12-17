"""Static Compose contract + real application API with simulated Docker commands."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4
import yaml
from ghde_labs.validation import CatalogManager
from ghde_labs.docker_backend import DockerBackend, project_name
from ghde_labs.application.catalog_management import CatalogManagement
from ghde_labs.infrastructure.adapters.catalog_management import LocalCatalogManagementAdapter

ROOT = Path(__file__).resolve().parents[2]
LAB = 'GHDE-APPSEC-001'

class AppSecTests(TestCase):
    def setUp(self):
        self.lab = CatalogManager(ROOT).list()[LAB]
        self.cfg = yaml.safe_load(self.lab.compose_file.read_text(encoding='utf-8'))
        self.calls = []
        self.session = SimpleNamespace(id=str(uuid4()))

    def runner(self, args, cwd, **kwargs):
        self.calls.append(args)
        if 'config' in args:
            cfg = dict(self.cfg)
            if '-p' in args:
                cfg['networks'] = {'default': {'name': project_name(self.session)+'_default'}}
            return json.dumps(cfg)
        if args[:3] == ['docker','image','inspect']:
            return json.dumps([{'Id':'sha256:'+'1'*64, 'Size':12345}])
        if 'build' in args or 'up' in args:
            return ''
        raise AssertionError(args)

    def test_manifest_matches_compose_and_local_ports(self):
        self.assertEqual(self.lab.version, '0.1.0-draft')
        self.assertEqual(set(self.cfg['services']), {'workstation','juice-shop','webgoat'})
        _, services = DockerBackend(self.lab,self.runner).validate(self.session)
        self.assertEqual(services, set(self.cfg['services']))
        self.assertEqual(len(self.lab.access),5)
        self.assertTrue(all(s['pull_policy']=='never' for s in self.cfg['services'].values()))
        self.assertEqual(sum('build' in s for s in self.cfg['services'].values()),1)

    def test_dashboard_detects_three_images_and_allows_build(self):
        svc = CatalogManagement(LocalCatalogManagementAdapter(ROOT,self.runner))
        data = svc.images(LAB)
        self.assertTrue(data['build_available'])
        self.assertEqual(len(data['images']),3)
        self.assertEqual([x['service'] for x in data['images'] if x['buildable']],['workstation'])
        svc.check_build(LAB)

    def test_explicit_build_and_provision_separated(self):
        backend = DockerBackend(self.lab,self.runner)
        self.assertEqual(backend.build()['built_services'],['workstation'])
        backend.provision(self.session,self.lab)
        builds = [a for a in self.calls if 'build' in a]
        ups = [a for a in self.calls if 'up' in a]
        self.assertEqual(len(builds),1)
        self.assertEqual(builds[0][-1],'workstation')
        self.assertEqual(len(ups),1)
        self.assertIn('--no-build',ups[0])
