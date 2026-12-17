"""Optional Chromium smoke test. Run on Linux as a non-root user with playwright.
Uses real HTTP uploads/downloads and browser events; native OS drag-out is manual.
"""
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import threading
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('editor',ROOT/'images/terminal/editor/server.py')
editor=importlib.util.module_from_spec(spec)
spec.loader.exec_module(editor)


def run():
    with tempfile.TemporaryDirectory() as temp:
        temp=Path(temp)
        root=temp/'workspace';root.mkdir()
        for folder in ('exercises','projects','exchange','livrable'):
            (root/folder).mkdir()
        physical=temp/'PC';physical.mkdir()
        (physical/'nested').mkdir()
        (physical/'nested'/'doc.txt').write_text('Bonjour GHDE')
        (physical/'data.bin').write_bytes(b'\x00\xff\x01')
        server=editor.EditorServer(('127.0.0.1',0),editor.Workspace(root))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
                page=browser.new_page(accept_downloads=True,viewport={'width':1280,'height':800})
                errors=[];requests=[];page.on('pageerror',lambda error: errors.append(str(error)));page.on('request',lambda r:requests.append(r.url))
                page.goto(f'http://127.0.0.1:{server.server_port}/')
                expect(page.locator('#status')).to_have_text('Workspace prêt.')
                row=lambda name: page.locator('#files .file-row').filter(has_text=name)
                row('projects').click()
                expect(page.locator('#folder-path')).to_have_text('workspace/projects')
                assert not any('/api/download-ticket' in url for url in requests)
                page.locator('#folder-picker').set_input_files(str(physical))
                expect(page.locator('#status')).to_contain_text('Import terminé',timeout=15000)
                assert (root/'projects/PC/nested/doc.txt').read_text()=='Bonjour GHDE'
                assert (root/'projects/PC/data.bin').read_bytes()==b'\x00\xff\x01'
                # OS-style file drop with real browser File bytes.
                page.locator('#drop-zone').evaluate("""node=>{
                  const dt=new DataTransfer();dt.items.add(new File([new Uint8Array([0,5,255])],'drop.bin'));
                  node.dispatchEvent(new DragEvent('drop',{dataTransfer:dt,bubbles:true,cancelable:true}));
                }""")
                expect(page.locator('#status')).to_contain_text('Import terminé')
                assert (root/'projects/drop.bin').read_bytes()==b'\x00\x05\xff'
                # Emulate Chromium's directory entry API, including empty directories.
                page.locator('#drop-zone').evaluate("""node=>{
                  const leaf={name:'note.txt',isFile:true,file:resolve=>resolve(new File(['hello'],'note.txt'))};
                  const dir=(name,children)=>({name,isDirectory:true,createReader:()=>{let sent=false;return {readEntries:resolve=>{resolve(sent?[]:children);sent=true;}};}});
                  const entry=dir('Dropped',[dir('empty',[]),dir('sub',[leaf])]);
                  const event=new Event('drop',{bubbles:true,cancelable:true});
                  Object.defineProperty(event,'dataTransfer',{value:{items:[{kind:'file',webkitGetAsEntry:()=>entry}],files:[],types:['Files'],getData:()=>''}});
                  node.dispatchEvent(event);
                }""")
                expect(page.locator('#status')).to_contain_text('Import terminé')
                assert (root/'projects/Dropped/empty').is_dir()
                assert (root/'projects/Dropped/sub/note.txt').read_text()=='hello'
                row('PC').click(modifiers=['Shift']);page.locator('#copy-selected').click()
                page.locator('#up').click();row('livrable').click()
                page.locator('#paste-selected').click()
                expect(page.locator('#status')).to_contain_text('Copié')
                row('PC').click(modifiers=['Shift']);page.once('dialog',lambda dialog: dialog.accept('Travaux'))
                page.locator('#rename-selected').click()
                expect(page.locator('#status')).to_contain_text('Déplacé')
                row('Travaux').click(modifiers=['Shift'])
                expect(page.locator('#drag-download')).to_be_enabled()
                page.locator('#drag-download').hover()
                with page.expect_download() as downloaded:
                    page.locator('#download-selected').click()
                assert downloaded.value.suggested_filename=='Travaux.zip'
                with ZipFile(downloaded.value.path()) as z:
                    assert z.read('Travaux/nested/doc.txt')==b'Bonjour GHDE'
                    assert z.read('Travaux/data.bin')==b'\x00\xff\x01'
                row('Travaux').click();row('data.bin').click(modifiers=['Shift'])
                with page.expect_download() as downloaded:
                    page.locator('#download-selected').click()
                assert downloaded.value.suggested_filename=='data.bin'
                assert downloaded.value.path().read_bytes()==b'\x00\xff\x01'
                page.locator('#cut-selected').click();page.locator('#up').click()
                page.locator('#paste-selected').click()
                expect(page.locator('#status')).to_contain_text('Déplacé')
                assert (root/'livrable/data.bin').exists()
                row('data.bin').drag_to(row('Travaux'))
                expect(page.locator('#status')).to_contain_text('Déplacé')
                assert (root/'livrable/Travaux/data.bin').exists()
                row('Travaux').click(modifiers=['Shift']);page.once('dialog',lambda dialog: dialog.accept())
                page.locator('#delete-selected').click()
                expect(page.locator('#status')).to_contain_text('Supprimé')
                assert not (root/'livrable/Travaux').exists()
                page.locator('#up').click();row('projects').click();row('PC').click();row('nested').click()
                before=len(requests)
                row('doc.txt').click()
                expect(page.locator('#editor')).to_have_value('Bonjour GHDE')
                assert not any('/api/download-ticket' in url for url in requests[before:])
                row('doc.txt').click(button='right')
                expect(page.locator('#file-context')).to_be_visible()
                page.keyboard.press('Escape')
                page.locator('#editor').fill('Nouveau contenu')
                page.locator('#save').click()
                expect(page.locator('#status')).to_contain_text('Enregistré')
                assert (root/'projects/PC/nested/doc.txt').read_text()=='Nouveau contenu'
                row('doc.txt').click()
                if os.environ.get('GHDE_SCREENSHOT'):
                    page.screenshot(path=os.environ['GHDE_SCREENSHOT'])
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown();thread.join(2);server.server_close()
    print('Chromium: import folder/file, drop file/folder, copy/cut/paste, rename, ZIP/binary download, internal drag, delete and editor save OK')


if __name__=='__main__':
    run()
