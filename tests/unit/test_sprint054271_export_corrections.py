"""Regression: published corrections can have the TAR epoch timestamp."""
import importlib.util
import io
import os
import tempfile
import threading
import unittest
import zipfile
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

POSIX = os.name == 'posix' and hasattr(os,'O_NOFOLLOW') and hasattr(os,'geteuid') and os.geteuid()!=0
ROOT=Path(__file__).resolve().parents[2]
if POSIX:
    spec=importlib.util.spec_from_file_location('editor_export_corrections',ROOT/'images/terminal/editor/server.py')
    editor=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(editor)


@unittest.skipUnless(POSIX,'Linux non-root workstation filesystem required')
class CorrectionExportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.workspace=self.root/'workspace'
        self.resources=self.root/'ressources'
        self.corrections=self.root/'correction'
        for directory in (self.workspace,self.resources,self.corrections):
            directory.mkdir()
        (self.workspace/'projects').mkdir()
        (self.workspace/'projects'/'data.txt').write_bytes(b'workspace')
        (self.resources/'ressource.txt').write_bytes(b'resource')
        correction=self.corrections/'corrigé.pdf'
        correction.write_bytes(b'%PDF correction')
        os.utime(correction,(0,0))
        correction.chmod(0o444)
        self.addCleanup(patch.stopall)
        patch.object(editor,'RESOURCE_ROOT',self.resources).start()
        patch.object(editor,'CORRECTION_ROOT',self.corrections).start()
        server=editor.EditorServer(('127.0.0.1',0),editor.Workspace(self.workspace))
        self.server=server
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()

    def post(self,operation):
        conn=HTTPConnection('127.0.0.1',self.server.server_port,timeout=8)
        try:
            conn.request('POST','/api/archive/'+operation,body=b'',headers={'X-GHDE-Editor':'workspace-v1'})
            response=conn.getresponse()
            return response.status,response.read()
        finally:
            conn.close()

    def read_zip(self,operation):
        status,data=self.post(operation)
        self.assertEqual(status,200,data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            return {name:archive.read(name) for name in archive.namelist()}

    def test_epoch_correction_and_complete_export(self):
        original=self.corrections/'corrigé.pdf'
        self.assertEqual(original.stat().st_mtime,0)
        self.assertEqual(self.read_zip('corrections'),{
            'corrections/':b'','corrections/corrigé.pdf':b'%PDF correction'})
        self.assertEqual(self.read_zip('all'),{
            'workspace/':b'','workspace/projects/':b'','workspace/projects/data.txt':b'workspace',
            'ressources/':b'','ressources/ressource.txt':b'resource',
            'corrections/':b'','corrections/corrigé.pdf':b'%PDF correction'})
        self.assertEqual(original.stat().st_mtime,0)

    def test_host_adapter_downloads_both_archives(self):
        import httpx
        from ghde_labs.infrastructure.adapters.workspace_transfer_runtime import transfer
        for kind in ('corrections','all'):
            with tempfile.TemporaryDirectory() as stage:
                archive=transfer(httpx.Client,self.server.server_port,kind,Path(stage))
                with zipfile.ZipFile(archive) as result:
                    self.assertEqual(result.read('corrections/corrigé.pdf'),b'%PDF correction')
                    self.assertIsNone(result.testzip())

    def test_empty_corrections_and_existing_resources(self):
        (self.corrections/'corrigé.pdf').unlink()
        self.assertEqual(self.read_zip('corrections'),{'corrections/':b''})
        self.assertIn('corrections/',self.read_zip('all'))
        self.assertEqual(self.read_zip('resources'),{
            'ressources/':b'','ressources/ressource.txt':b'resource'})

    def test_host_adapter_reports_limit(self):
        import httpx
        from ghde_labs.infrastructure.adapters.workspace_transfer_runtime import transfer
        from ghde_labs.application.workspace_transfer import TransferRejected
        with patch.object(editor,'MAX_TRANSFER',25), tempfile.TemporaryDirectory() as stage:
            with self.assertRaisesRegex(TransferRejected,'trop volumineux'):
                transfer(httpx.Client,self.server.server_port,'all',Path(stage))

    def test_combined_budget(self):
        with patch.object(editor,'MAX_TRANSFER',25):
            self.assertEqual(self.post('corrections')[0],200)
            self.assertEqual(self.post('all')[0],413)
        with patch.object(editor,'MAX_TREE',5):
            self.assertEqual(self.post('all')[0],413)

    def test_no_links_or_cross_root_paths(self):
        outside=self.root/'outside.txt'
        outside.write_bytes(b'outside')
        (self.corrections/'link').symlink_to(outside)
        self.assertEqual(self.post('corrections')[0],403)
        self.assertEqual(self.post('all')[0],403)

    def test_missing_correction_root(self):
        (self.corrections/'corrigé.pdf').unlink()
        self.corrections.rmdir()
        status,body=self.post('all')
        self.assertEqual(status,422)
        self.assertIn(b'corrections',body)
        self.assertNotIn(str(self.root).encode(),body)


if __name__=='__main__':
    unittest.main()
