"""Sprint 05.2.8: binary interchange, workspace operations and collector compatibility."""
import io
import os
import unittest
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import test_sprint0527_editor as previous
from test_sprint0527_editor import POSIX

if POSIX:
    from test_sprint0527_editor import module


@unittest.skipUnless(POSIX, 'Linux non-root file manager contract')
class FileManagerTests(unittest.TestCase):
    setUp = previous.EditorHTTPTests.setUp
    get = previous.EditorHTTPTests.get

    def post(self, endpoint, **data):
        return self.client.post('/api/'+endpoint, json=data)

    def upload(self, path, data, **headers):
        return self.client.post('/api/upload', params={'path':path}, content=data,
                                headers={'Content-Type':'application/octet-stream', **headers})

    def ticket(self, path, archive=False):
        result = self.post('download-ticket',path=path,archive=archive)
        self.assertEqual(result.status_code,200,result.text)
        return result.json()

    def move(self, src, dst, operation='move'):
        return self.post('transfer',source=src,destination=dst,operation=operation)

    def test_roundtrip_binary_nested_empty_copy_move_and_artifact(self):
        for path in ('projects/TP','projects/TP/empty','projects/TP/nested'):
            self.assertEqual(self.post('create',path=path,kind='directory').status_code,201)
        payload = bytes(range(256))*100
        self.assertEqual(self.upload('projects/TP/nested/épreuve.bin',payload).status_code,201)
        self.assertEqual(self.upload('projects/TP/zero.txt',b'').status_code,201)
        self.assertEqual(self.get('read','projects/TP/nested/épreuve.bin').status_code,415)
        ticket = self.ticket('projects/TP/nested/épreuve.bin')
        result = self.client.get(ticket['url'])
        self.assertEqual(result.content,payload)
        self.assertEqual(result.headers['content-type'],'application/octet-stream')
        self.assertIn('%C3%A9preuve.bin',result.headers['content-disposition'])
        self.assertEqual(self.move('projects/TP','livrable/TP','copy').status_code,200)
        self.assertEqual(self.move('livrable/TP','livrable/Projet').status_code,200)
        self.assertEqual(self.move('livrable/Projet','livrable/PROJET').status_code,200)
        self.assertEqual(self.move('livrable/PROJET/nested/épreuve.bin','livrable/result.bin').status_code,200)
        archive = self.client.get(self.ticket('livrable')['url'])
        self.assertEqual(archive.status_code,200,archive.text[:100] if archive.status_code!=200 else '')
        with ZipFile(io.BytesIO(archive.content)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read('livrable/result.bin'),payload)
            self.assertIn('livrable/PROJET/empty/',z.namelist())
            self.assertIn('livrable/PROJET/zero.txt',z.namelist())
        with ZipFile(io.BytesIO(self.client.get(self.ticket('',True)['url']).content)) as z:
            self.assertEqual(z.read('workspace/projects/TP/nested/épreuve.bin'),payload)
            self.assertEqual(z.read('workspace/livrable/result.bin'),payload)
        self.assertEqual(self.post('delete',path='projects/TP').status_code,200)
        self.assertFalse((self.root/'projects/TP').exists())
        self.assertTrue((self.root/'livrable/result.bin').exists())
        from ghde_labs.learning.artifacts import FilesystemArtifactStore
        store=FilesystemArtifactStore(self.root.parent/'artifacts')
        artifact=store.put_path(self.root,str(uuid4()))
        exported=self.root.parent/'artifact.zip'
        store.export(artifact,exported)
        with ZipFile(exported) as z:
            self.assertEqual(z.read('livrable/result.bin'),payload)
            self.assertFalse(any('ghde-editor-' in name for name in z.namelist()))
        self.assertEqual(self.post('delete',path='livrable/result.bin').status_code,200)

    def test_no_overwrite_protected_roots_and_recursive_self_move(self):
        self.assertEqual(self.upload('projects/file.bin',b'original').status_code,201)
        self.assertEqual(self.upload('projects/FILE.bin',b'new').status_code,409)
        self.assertEqual(self.upload('projects/file.bin',b'new').status_code,409)
        self.assertEqual(self.upload('livrable/file.bin',b'second').status_code,201)
        for op in ('copy','move'):
            self.assertEqual(self.move('projects/file.bin','livrable/file.bin',op).status_code,409)
        self.assertEqual(self.move('projects','projects/deeper','copy').status_code,409)
        self.assertEqual(self.move('projects','renamed').status_code,403)
        self.assertEqual(self.post('delete',path='projects').status_code,403)
        self.assertEqual(self.post('delete',path='').status_code,400)
        self.assertEqual((self.root/'projects/file.bin').read_bytes(),b'original')
        self.assertEqual((self.root/'livrable/file.bin').read_bytes(),b'second')

    def test_bad_paths_links_specials_and_guard(self):
        (self.root/'projects/link').symlink_to(self.outside)
        os.link(self.outside,self.root/'projects/hard')
        os.mkfifo(self.root/'projects/pipe')
        (self.root/'dirlink').symlink_to(self.outside.parent,target_is_directory=True)
        for path in ('../secret.txt','/etc/passwd','dirlink/new','projects/../../evil'):
            self.assertIn(self.upload(path,b'evil').status_code,(400,403))
        for path in ('projects/link','projects/hard','projects/pipe'):
            self.assertEqual(self.post('download-ticket',path=path,archive=False).status_code,403)
            self.assertEqual(self.move(path,'livrable/foo','copy').status_code,403)
            self.assertEqual(self.move(path,'livrable/foo').status_code,403)
            self.assertEqual(self.post('delete',path=path).status_code,403)
        self.assertEqual(self.move('projects','copy','copy').status_code,403)
        self.assertEqual(self.client.get(self.ticket('projects',True)['url']).status_code,403)
        self.assertEqual(self.outside.read_text(),'outside')
        self.assertFalse((self.root.parent/'new').exists())
        self.assertFalse((self.root/'copy').exists())
        self.assertEqual(self.upload('x',b'x',**{'X-GHDE-Editor':'bad'}).status_code,403)
        self.assertEqual(self.client.post('/api/delete',json={'path':'projects'},headers={'Sec-Fetch-Site':'cross-site'}).status_code,403)
        self.assertEqual(self.client.get('/api/download?ticket=unknown').status_code,404)
        self.assertEqual(self.client.get(self.ticket('livrable')['url'],headers={'Sec-Fetch-Site':'same-site'}).status_code,403)
        self.assertEqual(self.client.get('/api/download?path=projects').status_code,400)
        self.assertEqual(self.upload('file.bin',b'x'*(module.MAX_UPLOAD+1)).status_code,413)

    def test_chunked_upload_sequence_atomic_publication_and_abort(self):
        payload=b'\x00\xff'*(7*1024*1024)  # 14 MiB, beyond one gateway request
        ticket=self.post('upload-begin',path='projects/large.bin',size=len(payload)).json()['ticket']
        def chunk(offset, data, token=ticket):
            return self.client.post('/api/upload-chunk',params={'ticket':token,'offset':offset},
                                    content=data,headers={'Content-Type':'application/octet-stream'})
        self.assertEqual(chunk(1,b'x').status_code,409)
        self.assertEqual(self.post('upload-finish',ticket=ticket).status_code,409)
        split=module.MAX_UPLOAD
        self.assertEqual(chunk(0,payload[:split]).json()['offset'],split)
        self.assertFalse((self.root/'projects/large.bin').exists())
        self.assertEqual(chunk(0,b'x').status_code,409)
        self.assertEqual(chunk(split,payload[split:]).json()['offset'],len(payload))
        self.assertEqual(self.post('upload-finish',ticket=ticket).status_code,200)
        self.assertEqual((self.root/'projects/large.bin').read_bytes(),payload)
        self.assertEqual(self.client.get(self.ticket('projects/large.bin')['url']).content,payload)
        self.assertEqual(self.post('upload-finish',ticket=ticket).status_code,404)
        aborted=self.post('upload-begin',path='projects/abort.bin',size=2).json()['ticket']
        self.assertEqual(chunk(0,b'x',aborted).status_code,200)
        self.assertEqual(self.post('upload-abort',ticket=aborted).status_code,200)
        self.assertFalse((self.root/'projects/abort.bin').exists())
        self.assertFalse(any(self.root.parent.glob('.ghde-editor-*')))
        self.assertEqual(self.post('upload-begin',path='projects/over',size=module.MAX_TRANSFER+1).status_code,413)

    def test_staged_upload_rejects_truncation_and_limits(self):
        with self.assertRaises(module.EditorError):
            module.Workspace(self.root).upload('projects/truncated',io.BytesIO(b'short'),99)
        self.assertFalse((self.root/'projects/truncated').exists())
        self.assertFalse(any(self.root.parent.glob('.ghde-editor-*')))
        self.assertEqual(self.upload('projects/large.bin',b'x'*(2*1024*1024)).status_code,201)
        self.assertEqual(self.client.get(self.ticket('projects/large.bin')['url']).content,b'x'*(2*1024*1024))
        self.assertEqual(self.get('read','projects/large.bin').status_code,413)


class OfflineRecipeTests(unittest.TestCase):
    def test_offline_image_requires_existing_base_and_copies_editor(self):
        df=(Path(__file__).resolve().parents[2]/'images/terminal/Dockerfile.offline').read_text()
        self.assertIn('ARG BASE_IMAGE=ghde-terminal:0.2.1-dev',df)
        self.assertIn('COPY editor/',df)
        self.assertIn('USER student',df)
        self.assertNotIn('apt-get',df)
        self.assertNotIn('pip install',df)


    def test_workspace_is_created_at_runtime_not_baked_into_image(self):
        images=Path(__file__).resolve().parents[2]/'images/terminal'
        normal=(images/'Dockerfile').read_text()
        offline=(images/'Dockerfile.offline').read_text()
        entrypoint=(images/'entrypoint.sh').read_text()
        self.assertNotIn('mkdir -p /home/student/workspace',normal)
        self.assertNotIn('chown -R student:student /home/student/workspace',normal)
        self.assertIn('RUN rm -rf /home/student/workspace',offline)
        self.assertIn('mkdir -p "$WORKSPACE/exercises"',entrypoint)
        self.assertNotIn('rm -rf',entrypoint)
