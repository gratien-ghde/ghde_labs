"""Bounded transfer to the already verified local, non-root editor.

Only fixed endpoint names and server-owned temporary files are used.
"""
import json
import re
import struct
import time
import httpx
from zipfile import ZipFile, ZIP_DEFLATED
import unicodedata

from .deliverables_runtime import _bounded_stream, unpack_editor_snapshot
from ...validation import ValidationError
from ...application.workspace_transfer import MAX_ARCHIVE, TransferRejected
HEADERS = {'X-GHDE-Editor':'workspace-v1','Accept-Encoding':'identity'}


def bounded_zip_layout(path, limit):
    """Only single-disk, bounded, standard ZIPs; count real central entries first."""
    with open(path,'rb') as stream:
        stream.seek(0,2)
        length=stream.tell()
        stream.seek(max(0,length-65557))
        tail=stream.read()
        index=tail.rfind(b"PK\x05\x06")
        if index<0 or len(tail)-index<22:
            raise ValidationError('Invalid or excessive ZIP directory')
        end=length-len(tail)+index
        _,disk,start_disk,on_disk,count,size,offset,comment=struct.unpack_from('<4s4H2IH',tail,index)
        if (disk or start_disk or on_disk!=count or not 1<=count<=limit or
                offset+size!=end or index+22+comment!=len(tail)):
            raise ValidationError('Invalid or excessive ZIP directory')
        stream.seek(offset)
        for _ in range(count):
            header=stream.read(46)
            if len(header)!=46 or header[:4]!=b"PK\x01\x02":
                raise ValidationError('Invalid or excessive ZIP directory')
            flags,method=struct.unpack_from('<2H',header,8)
            if flags&1 or method not in (0,8):
                raise ValidationError('Unsupported ZIP compression or encryption')
            name,extra,comment=struct.unpack_from('<3H',header,28)
            if stream.tell()+name+extra+comment>end:
                raise ValidationError('Invalid or excessive ZIP directory')
            stream.seek(name+extra+comment,1)
        if stream.tell()!=end:
            raise ValidationError('Invalid or excessive ZIP directory')


# Only accept a fixed vocabulary from the untrusted editor, never arbitrary text.
_IMPORT_ERRORS={
    'Échange atomique impossible sur ce workspace (EXDEV). Mettez à jour la workstation ; le contenu initial est intact.':
        'Échange atomique impossible (EXDEV). Mettez à jour l’image et recréez la workstation après sauvegarde ; le workspace initial est intact.',
    'Le système de fichiers ne permet pas la restauration atomique. Le contenu initial est intact.':
        'Le système de fichiers ne permet pas la restauration atomique. Le workspace initial est intact.',
    'Page introuvable.':'Fonction indisponible : mettez à jour le conteneur workstation.',
    'Formats ZIP mélangés : utilisez une racine workspace/ seule ou le contenu direct.':'Formats ZIP mélangés : utilisez une racine workspace/ seule ou le contenu direct.',
    'Les liens symboliques sont interdits.':'Le workspace actuel contient un lien symbolique interdit.',
    'Noms non portables dans le workspace.':'Le workspace actuel contient des noms non portables.',
    'Liens et fichiers spéciaux interdits.':'Le ZIP ou le workspace actuel contient des liens ou des fichiers spéciaux interdits.',
    'Nom de fichier non autorisé ou non portable.':'Un nom de fichier du ZIP ou du workspace actuel n’est pas portable.',
    'Noms incompatibles avec Windows dans ce dossier.':'Le workspace actuel contient des noms incompatibles avec Windows.',
    'Sélection supérieure à 100 Mio.':'Le workspace actuel dépasse la limite de 100 Mio.',
    'Trop d’éléments (limite : 10 000).':'Le workspace actuel dépasse la limite de 10 000 éléments.',
    'Une archive contenant uniquement workspace/ est requise.':'Le ZIP ne doit contenir que la racine workspace/.',
    'Racine workspace/ manquante.':'Racine workspace/ manquante dans le ZIP.',
    'Archive ZIP invalide ou chemins incompatibles.':'ZIP invalide ou chemins incompatibles.',
    'Accès refusé.':'Accès refusé dans le poste de travail.',
    'Le workspace ou l’archive a changé. Recommencez la prévisualisation.':'Le workspace ou l’archive a changé ; recommencez la prévisualisation.',
    'Le workspace a changé pendant la restauration.':'Le workspace a changé ; recommencez la prévisualisation.',
    'Espace de stockage insuffisant.':'Espace de stockage insuffisant.',
}

def _reject_import(response,operation,deadline):
    status=response.status_code
    raw=bytearray()
    try:
        _bounded_stream(response,8192,deadline,raw.extend)
        body=json.loads(raw)
        message=_IMPORT_ERRORS.get(body.get('error')) if isinstance(body,dict) and isinstance(body.get('error'),str) else None
    except (ValueError,httpx.HTTPError):message=None
    if message:raise TransferRejected(message)
    messages={404:'Fonction ou dossier indisponible : vérifiez la version et l’état de la workstation.',
              409:'Le workspace a changé ou contient des éléments incompatibles ; recommencez la prévisualisation.',
              413:'Archive ou workspace trop volumineux ou trop de fichiers.',
              429:'Le poste de travail est occupé ; réessayez.',
              503:'La restauration sécurisée est indisponible sur ce poste de travail.',
              507:'Espace de stockage insuffisant.'}
    label='la prévisualisation' if operation=='preview' else 'la restauration'
    raise TransferRejected(messages.get(status,'Le poste de travail a refusé '+label+' (HTTP '+str(status)+'). Vérifiez le ZIP, le workspace actuel et les droits.'))


def _require_archive_api(client,base,operation,deadline):
    """A body-free, bounded handshake avoids uploading to an obsolete service."""
    with client.stream('GET',base+'/api/archive/capabilities',headers=HEADERS) as response:
        if response.status_code==404:
            raise TransferRejected('Cette session utilise une workstation sans API de transfert v2. Mettez à jour le conteneur de cette session (pas seulement le tag de l’image).')
        if response.status_code!=200:
            raise TransferRejected('Vérification de la compatibilité workstation impossible (HTTP '+str(response.status_code)+').')
        raw=bytearray()
        _bounded_stream(response,8192,deadline,raw.extend)
    try:cap=json.loads(raw)
    except ValueError as exc:raise TransferRejected('Contrat de transfert workstation invalide.') from exc
    if (not isinstance(cap,dict) or cap.get('archive_api_version')!=2
        or not isinstance(cap.get('operations'),list) or operation not in cap['operations']
        or cap.get('import_formats')!=['direct','workspace-root']):
        raise TransferRejected('API de transfert workstation incompatible ; mettez à jour le conteneur de cette session.')


def _direct_workspace_archive(root,staging,original):
    # Keep the established editor/collector format unchanged internally.
    # A literal top-level "workspace" is reserved; use the legacy wrapper in
    # that exceptional case to preserve an unambiguous round trip.
    if any(unicodedata.normalize('NFC',p.name).casefold()=='workspace' for p in root.iterdir()):
        return original
    result=staging/'workspace-direct.zip'
    with ZipFile(result,'w',ZIP_DEFLATED,compresslevel=1) as out:
        for path in sorted(root.rglob('*')):
            name=path.relative_to(root).as_posix()
            if path.is_dir():out.writestr(name+'/',b'')
            else:out.write(path,name)
    if result.stat().st_size>MAX_ARCHIVE:raise TransferRejected('Archive exportée trop volumineuse.')
    bounded_zip_layout(result,10000)
    return result


def transfer(factory, port, operation, staging, source=None, confirmation=None):
    base=f'http://127.0.0.1:{port}'
    deadline=time.monotonic()+180
    try:
        with factory(trust_env=False,follow_redirects=False,timeout=90) as client:
            if operation in ('workspace','resources','corrections','all'):
                archive=staging/'export.zip'
                if operation=='workspace':
                    with client.stream('POST',base+'/api/download-ticket',json={'path':'','archive':True},headers=HEADERS) as r:
                        if r.status_code!=200:raise ValidationError('Workspace unavailable')
                        raw=bytearray()
                        _bounded_stream(r,8192,deadline,raw.extend)
                    ticket=json.loads(raw).get('url')
                    if not isinstance(ticket,str) or not re.fullmatch(r'/api/download\?ticket=[a-f0-9]{64}',ticket):
                        raise ValidationError('Invalid editor download ticket')
                    request=client.stream('GET',base+ticket,headers=HEADERS)
                elif operation=='resources':
                    request=client.stream('POST',base+'/api/archive/resources',content=b'',headers=HEADERS)
                else:
                    request=client.stream('POST',base+'/api/archive/'+operation,content=b'',headers=HEADERS)
                with request as r:
                    if r.status_code==404 and operation in ('resources','corrections','all'):raise TransferRejected('Export indisponible : mettez à jour l’image workstation.')
                    if r.status_code!=200:
                        if operation in ('corrections','all'):
                            messages={
                                403:'Accès refusé ou fichier non autorisé dans un espace exporté.',
                                409:'Un fichier a changé ou son nom est incompatible ; réessayez.',
                                413:'Archive ou workspace trop volumineux ou trop de fichiers.',
                                422:'Un répertoire ou fichier à exporter est indisponible.',
                                507:'Espace de stockage insuffisant.',
                            }
                            if r.status_code in messages:raise TransferRejected(messages[r.status_code])
                        raise TransferRejected('Archive indisponible : vérifiez les droits, les fichiers et les limites de taille.')
                    with archive.open('xb') as dst:
                        _bounded_stream(r,MAX_ARCHIVE,deadline,dst.write)
                # The workstation is untrusted. Validate its archive again before delivery.
                bounded_zip_layout(archive,10001)
                validation=staging/'validation';validation.mkdir()
                if operation in ('corrections','all'):
                    return archive
                root=unpack_editor_snapshot(archive,validation,'workspace' if operation=='workspace' else 'ressources',{'bytes':0,'entries':-1})
                return _direct_workspace_archive(root,staging,archive) if operation=='workspace' else archive
            if operation not in ('preview','restore') or source is None:
                raise ValidationError('Invalid archive operation')
            try:bounded_zip_layout(source,10001)
            except ValidationError as exc:
                raise TransferRejected('ZIP non pris en charge : archive invalide, chiffrée ou trop de fichiers.') from exc
            _require_archive_api(client,base,operation,deadline)
            headers={**HEADERS,'Content-Type':'application/zip','Content-Length':str(source.stat().st_size)}
            if operation=='restore':
                headers.update({'X-GHDE-Archive-SHA256':confirmation[0],'X-GHDE-Workspace-Revision':confirmation[1]})
            with source.open('rb') as stream,client.stream('POST',base+'/api/archive/'+operation,
                    content=stream,headers=headers) as r:
                if r.status_code!=200:
                    _reject_import(r,operation,deadline)
                raw=bytearray()
                _bounded_stream(r,256*1024,deadline,raw.extend)
            result=json.loads(raw)
            expected='preview' if operation=='preview' else 'restored'
            if not isinstance(result,dict) or result.get('status')!=expected:
                raise ValidationError('Invalid editor response')
            # Project only the expected fields; never expose arbitrary runtime metadata.
            clean={'status':expected}
            for key in ('archive_sha256','workspace_revision'):
                v=result.get(key)
                if not isinstance(v,str) or not re.fullmatch('[a-f0-9]{64}',v):
                    raise ValidationError('Invalid editor revision')
                clean[key]=v
            for key in ('files','bytes','added','removed','changed'):
                v=result.get(key)
                if type(v) is not int or not 0<=v<=(100*1024*1024 if key=='bytes' else 10000):
                    raise ValidationError('Invalid editor inventory')
                clean[key]=v
            examples=result.get('examples')
            if not isinstance(examples,dict):raise ValidationError('Invalid editor inventory')
            clean['examples']={}
            for key in ('added','removed','changed'):
                items=examples.get(key)
                if not isinstance(items,list) or len(items)>30 or any(not isinstance(x,str) or len(x)>4096 for x in items):
                    raise ValidationError('Invalid editor inventory')
                clean['examples'][key]=items
            return clean
    except TransferRejected:raise
    except httpx.TimeoutException as exc:
        raise TransferRejected('Le poste de travail ne répond pas dans le délai prévu ; réessayez.') from exc
    except httpx.HTTPError as exc:
        raise TransferRejected('Connexion au poste de travail impossible ou interrompue. Vérifiez que son éditeur est accessible.') from exc
    except (ValueError,AttributeError) as exc:
        raise TransferRejected('Réponse du poste de travail invalide ; vérifiez la version de son image.') from exc
    except OSError as exc:
        raise TransferRejected('Lecture ou écriture de l’archive impossible sur le serveur.') from exc
