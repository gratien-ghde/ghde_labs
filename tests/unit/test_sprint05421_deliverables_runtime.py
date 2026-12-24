"""Defensive local workstation download tests; no live Docker or Internet."""
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import httpx

from ghde_labs.infrastructure.adapters.deliverables_runtime import capture_editor_deliverables, unpack_editor_snapshot
from ghde_labs.learning.deliverables import targets_from_activities
from ghde_labs.validation import ValidationError


def zip_bytes(entries):
    out=io.BytesIO()
    with ZipFile(out,'w') as z:
        for name,value in entries:z.writestr(name,value)
    return out.getvalue()


class DeliverableRuntimeTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.calls=[]
        self.last=None
        self.zip_data=zip_bytes([('report.pdf',b'actual report')])
        self.bad_ticket=False
        self.missing=False
        self.redirect=False

    def client(self,**kwargs):
        self.assertFalse(kwargs['trust_env'])
        self.assertFalse(kwargs['follow_redirects'])
        def handler(req):
            self.calls.append(req)
            self.assertEqual(req.url.host,'127.0.0.1')
            self.assertEqual(req.url.port,12345)
            if req.method=='POST':
                self.assertEqual(req.url.path,'/api/download-ticket')
                self.assertEqual(req.headers['X-GHDE-Editor'],'workspace-v1')
                self.last=json.loads(req.content)
                if self.missing or self.last['path'].endswith('optional.txt'):
                    return httpx.Response(404,stream=httpx.ByteStream(b''))
                ticket='https://example.invalid/data' if self.bad_ticket else '/api/download?ticket='+'a'*64
                return httpx.Response(200,stream=httpx.ByteStream(json.dumps({'url':ticket}).encode()))
            self.assertEqual(req.url.path,'/api/download')
            if self.redirect:return httpx.Response(302,headers={'Location':'https://example.invalid/'},stream=httpx.ByteStream(b''))
            return httpx.Response(200,stream=httpx.ByteStream(self.zip_data))
        return httpx.Client(transport=httpx.MockTransport(handler),**kwargs)

    def run_capture(self,targets=None):
        return capture_editor_deliverables(self.client,12345,targets or [{'path':'livrable/report.pdf','required':True}],self.root)

    def test_exact_file_optional_missing(self):
        result=self.run_capture([{'path':'livrable/report.pdf','required':True},{'path':'livrable/optional.txt','required':False}])
        self.assertEqual(result.files[0].name,'report.pdf')
        self.assertEqual(result.files[0].read_bytes(),b'actual report')
        self.assertEqual(result.metadata['deliverables'][-1]['status'],'missing_optional')
        self.assertEqual(len(self.calls),3)

    def test_directory_capture(self):
        self.zip_data=zip_bytes([('project/',b''),('project/code.txt',b'code')])
        result=self.run_capture([{'path':'livrable/project','required':True}])
        self.assertEqual((result.files[0]/'code.txt').read_bytes(),b'code')

    def test_required_missing_and_invalid_ticket(self):
        self.missing=True
        with self.assertRaisesRegex(ValidationError,'Required deliverable missing'):self.run_capture()
        self.assertEqual(len(self.calls),1)
        self.missing=False;self.bad_ticket=True
        with self.assertRaisesRegex(ValidationError,'Invalid editor download ticket'):self.run_capture()
        self.assertEqual(len(self.calls),2)

    def test_redirect_not_followed(self):
        self.redirect=True
        with self.assertRaisesRegex(ValidationError,'download failed'):self.run_capture()
        self.assertEqual(len(self.calls),2)

    def test_unexpected_or_special_archive_entry_rejected(self):
        link=ZipInfo('report.pdf')
        link.create_system=3;link.external_attr=(stat.S_IFLNK|0o777)<<16
        for entries in ([('unrelated.txt',b'other')],[(link,b'not a regular file')], [('report.pdf/',b''),('report.pdf/../other',b'x')]):
            with self.subTest(entries=entries):
                archive=self.root/'input.zip';archive.write_bytes(zip_bytes(entries))
                stage=Path(tempfile.mkdtemp(dir=self.root))
                with self.assertRaises(ValidationError):unpack_editor_snapshot(archive,stage,'report.pdf',{'bytes':0,'entries':0})

    def test_invalid_or_overlapping_target_paths(self):
        with self.assertRaises(ValidationError):self.run_capture([{'path':'projects/source.txt','required':True}])
        self.assertEqual(self.calls,[])
        activity={'enabled':True,'evaluations':['report'],'deliverables':[
            {'path':'livrable/folder','required':True},{'path':'livrable/folder/detail.pdf','required':True}]}
        with self.assertRaises(ValidationError):targets_from_activities([activity],'report')
