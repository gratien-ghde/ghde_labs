"""Navigation hot path: one Docker call per live observation, no trust in arbitrary ports."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from ghde_labs.docker_backend import DockerBackend, project_name
from ghde_labs.models import Session, SessionState
from ghde_labs.validation import CatalogManager, ValidationError

ROOT=Path(__file__).resolve().parents[2]


class GatewayFastProbeTests(unittest.TestCase):
    def setUp(self):
        lab=CatalogManager(ROOT).list()['GHDE-OT-001']
        self.session=Session(str(uuid4()),'g','p',lab.id,lab.version,'docker',SessionState.RUNNING,'now')
        self.name=project_name(self.session)+'-workstation-1'
        self.access=[{'service':'workstation','container_port':port,'url':f'http://127.0.0.1:{host}/','type':kind}
                     for port,host,kind in [(7681,54321,'terminal'),(7682,54322,'editor')]]
        self.details={'observed':{'containers':[{'name':self.name,'service':'workstation'}]},'access':self.access}
        self.row={'Name':'/'+self.name,'Config':{'Labels':{'com.docker.compose.project':project_name(self.session),
                                                         'com.docker.compose.service':'workstation'}},
                  'State':{'Status':'running','Health':{'Status':'healthy'}},
                  'NetworkSettings':{'Ports':{'7681/tcp':[{'HostIp':'127.0.0.1','HostPort':'54321'}],
                                              '7682/tcp':[{'HostIp':'127.0.0.1','HostPort':'54322'}]}}}
        self.runner=Mock(side_effect=lambda *a,**k:json.dumps([self.row]))
        self.backend=DockerBackend(lab,self.runner)

    def test_one_inspect_for_all_endpoints(self):
        self.assertEqual(self.backend.verify_gateway_access(self.session,self.details),self.access)
        self.runner.assert_called_once()
        self.assertEqual(self.runner.call_args.args[0],['docker','container','inspect','--',self.name])
        self.assertEqual(self.runner.call_args.kwargs['timeout'],10)

    def test_wrong_project_wrong_service_unhealthy_or_changed_ports_denied(self):
        original=copy.deepcopy(self.row)
        for modify in (
            lambda r:r['Config']['Labels'].__setitem__('com.docker.compose.project','other'),
            lambda r:r['Config']['Labels'].__setitem__('com.docker.compose.service','other'),
            lambda r:r['State'].__setitem__('Status','exited'),
            lambda r:r['State']['Health'].__setitem__('Status','unhealthy'),
            lambda r:r['NetworkSettings']['Ports']['7682/tcp'][0].__setitem__('HostPort','60000'),
            lambda r:r['NetworkSettings']['Ports']['7682/tcp'][0].__setitem__('HostIp','0.0.0.0'),
            lambda r:r['NetworkSettings']['Ports'].__setitem__('9999/tcp',[{'HostIp':'127.0.0.1','HostPort':'6666'}]),
        ):
            self.row=copy.deepcopy(original)
            modify(self.row)
            with self.assertRaises(ValidationError):
                self.backend.verify_gateway_access(self.session,self.details)

    def test_missing_stored_container_denied(self):
        self.details['observed']['containers']=[]
        with self.assertRaises(ValidationError):
            self.backend.verify_gateway_access(self.session,self.details)
        self.runner.assert_not_called()
