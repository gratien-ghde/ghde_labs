"""Local editor archive round trips and defensive validation; no Docker required."""
import importlib.util
import io
import errno
import ctypes
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[2]
POSIX=os.name=='posix' and hasattr(os,'O_NOFOLLOW') and hasattr(os,'geteuid') and os.geteuid()!=0
if POSIX:
    spec=importlib.util.spec_from_file_location('editor_archive',ROOT/'images/terminal/editor/server.py')
    editor=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(editor)


@unittest.skipUnless(POSIX,'Linux non-root workstation filesystem required')
class WorkspaceArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'workspace';self.root.mkdir()
        for name in editor.STANDARD_DIRS:(self.root/name).mkdir()
        (self.root/'livrable'/'old.txt').write_text('old')
        self.workspace=editor.Workspace(self.root)

    def archive(self, entries=None, *, wrapped=True):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w') as z:
            if wrapped:z.writestr('workspace/',b'')
            for name,value in (entries or [('workspace/livrable/new.txt',b'new'),('workspace/projects/empty/',b'')]):
                z.writestr(name,value)
        return stream.getvalue()

    def preview(self,data):
        return self.workspace.restore_archive(io.BytesIO(data),len(data))

    def restore(self,data,preview):
        return self.workspace.restore_archive(io.BytesIO(data),len(data),
                    expected_archive=preview['archive_sha256'],expected_revision=preview['workspace_revision'])

    def test_preview_and_restore(self):
        data=self.archive();before=self.preview(data)
        self.assertEqual(before['status'],'preview')
        self.assertEqual(before['removed'],1)
        self.assertEqual(before['added'],2)
        self.assertTrue((self.root/'livrable'/'old.txt').exists())
        self.assertEqual(self.restore(data,before)['status'],'restored')
        self.assertFalse((self.root/'livrable'/'old.txt').exists())
        self.assertEqual((self.root/'livrable'/'new.txt').read_bytes(),b'new')
        self.assertTrue((self.root/'projects/empty').is_dir())

    def test_atomic_exchange_failure_preserves_current_workspace(self):
        data=self.archive()
        preview=self.preview(data)
        class FailingRename:
            def __call__(self,*args):
                ctypes.set_errno(errno.EXDEV)
                return -1
        class Libc:
            renameat2=FailingRename()
        with patch.object(editor.ctypes,'CDLL',return_value=Libc()):
            with self.assertRaises(editor.EditorError) as error:
                self.restore(data,preview)
        self.assertEqual(error.exception.status,503)
        self.assertIn('EXDEV',str(error.exception))
        self.assertEqual((self.root/'livrable/old.txt').read_text(),'old')
        self.assertFalse((self.root/'livrable/new.txt').exists())
        self.assertFalse(any(self.root.parent.glob('.ghde-editor-*')))

    def test_direct_layout_with_root_files_and_missing_standard_dirs(self):
        data=self.archive([('projects/new.txt',b'new'),('.hidden',b'hidden'),
                           ('livrable/nested.zip',b'opaque')],wrapped=False)
        p=self.preview(data)
        self.assertTrue((self.root/'livrable/old.txt').exists())
        self.assertEqual(self.restore(data,p)['status'],'restored')
        self.assertEqual((self.root/'projects/new.txt').read_bytes(),b'new')
        self.assertEqual((self.root/'.hidden').read_bytes(),b'hidden')
        self.assertEqual((self.root/'livrable/nested.zip').read_bytes(),b'opaque')
        self.assertTrue(all((self.root/d).is_dir() for d in editor.STANDARD_DIRS))

    def test_direct_validation_rejects_ambiguous_or_invalid_layouts(self):
        for entries in [
            [('projects/../escape.txt',b'no')],
            [('Projects/a.txt',b'no')],
            [('projects/A.txt',b'a'),('projects/a.txt',b'b')],
            [('workspace/',b''),('livrable/x.txt',b'x')],
            [('workspace/livrable/x.txt',b'x')],
        ]:
            with self.subTest(entries=entries),self.assertRaises(editor.EditorError):
                self.preview(self.archive(entries,wrapped=False))
        self.assertEqual((self.root/'livrable/old.txt').read_text(),'old')

    def test_export_round_trip_and_stale_confirmation(self):
        ticket=self.workspace.download_ticket('',True)['url'].split('=')[1]
        with self.workspace.download(ticket) as (f,*_):data=f.read()
        preview=self.preview(data)
        self.assertEqual((preview['added'],preview['removed'],preview['changed']),(0,0,0))
        (self.root/'livrable'/'old.txt').write_text('edited')
        with self.assertRaises(editor.EditorError):self.restore(data,preview)
        self.assertEqual((self.root/'livrable/old.txt').read_text(),'edited')

    def test_malformed_and_ambiguous_archives_leave_work_untouched(self):
        for entries in [
            [('outside.txt',b'no')],
            [('workspace/projects/../escaped.txt',b'no')],
            [('workspace/projects/A.txt',b'1'),('workspace/projects/a.txt',b'2')],
            [('workspace/projects',b'file')],
        ]:
            with self.subTest(entries=entries),self.assertRaises(editor.EditorError):
                self.preview(self.archive(entries))
        with self.assertRaises(editor.EditorError):self.preview(b'invalid')
        self.assertEqual((self.root/'livrable/old.txt').read_text(),'old')

    def test_reject_special_members_and_changed_archive(self):
        info=zipfile.ZipInfo('workspace/livrable/link')
        info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16
        with self.assertRaises(editor.EditorError):self.preview(self.archive([(info,b'old.txt')]))
        data=self.archive();preview=self.preview(data)
        changed=self.archive([('workspace/livrable/other.txt',b'other')])
        with self.assertRaises(editor.EditorError):self.restore(changed,preview)
        self.assertTrue((self.root/'livrable/old.txt').exists())

    def test_expansion_and_entry_limits(self):
        data=self.archive([('workspace/livrable/oversized.txt',b'123456')])
        with patch.object(editor,'MAX_TRANSFER',5),self.assertRaises(editor.EditorError):
            self.preview(data)
        with patch.object(editor,'MAX_TREE',1),self.assertRaises(editor.EditorError):
            self.preview(self.archive())
        self.assertTrue((self.root/'livrable/old.txt').exists())

    def test_resource_root_only(self):
        resources=Path(self.tmp.name)/'ressources';resources.mkdir()
        (resources/'guide.txt').write_text('guide')
        (Path(self.tmp.name)/'correction').mkdir()
        (Path(self.tmp.name)/'correction'/'secret.txt').write_text('private')
        reader=editor.Workspace(resources,archive_root='ressources',staging_dir=self.root.parent)
        ticket=reader.download_ticket('',True)['url'].split('=')[1]
        with reader.download(ticket) as (f,*_),zipfile.ZipFile(f) as z:
            self.assertEqual(set(z.namelist()),{'ressources/','ressources/guide.txt'})
