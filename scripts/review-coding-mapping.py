"""One-time local trainer review of actual diagnostic snapshots. No Docker changes."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from ghde_labs.learning.coding_observation import MAPPINGS
from ghde_labs.learning.coding_validation import REVIEW_FILE
from ghde_labs.learning.juice_shop_coding import IMAGE_ID
from ghde_labs.wiring import build_learning_engine
from ghde_labs.application.coding_observations import CodingObservations

def main():
    ap=argparse.ArgumentParser(description='Validation locale du mapping Coding Challenges')
    ap.add_argument('session_id')
    ap.add_argument('attempt_ids',nargs='+',help='Identifiants des observations de diagnostic (coding-collect)')
    args=ap.parse_args()
    service=CodingObservations(build_learning_engine(ROOT))
    docs=[]
    for aid in args.attempt_ids:
        result=service.show(args.session_id,aid)
        if result['status']!='collected':raise SystemExit('Observation indisponible : '+aid)
        docs.append(result['data'])
    identities={(d['application_version'],d['image_id']) for d in docs}
    if len(identities)!=1:raise SystemExit('Les observations doivent provenir de la même version/image.')
    version,image=identities.pop()
    if version not in MAPPINGS or not IMAGE_ID.fullmatch(image):raise SystemExit('Version ou image non prise en charge.')
    mapping=MAPPINGS[version]
    cases={code:[] for code in mapping}
    disabled=[]
    for d in docs:
        for row in d['items']:
            if row['availability']=='listed' and type(row['raw_coding_status']) is int and row['raw_coding_status'] in cases:
                cases[row['raw_coding_status']].append((d['observed_at'],row['id']))
            if row['availability']=='disabled':disabled.append(row['id'])
    if any(not v for v in cases.values()):
        raise SystemExit('États non observés : '+', '.join(str(k) for k,v in cases.items() if not v)+
                         '. Collectez après avoir terminé Find It uniquement, puis après Fix It.')
    if not disabled:raise SystemExit('Aucun challenge désactivé observé ; vérifier le catalogue complet.')
    print('Version',version,'Image',image)
    print('Comparez les preuves UI contemporaines aux relevés. Ne confirmez PAS en cas de doute.')
    for code,expected in mapping.items():
        print('\nÉtat brut',code,': exemples',cases[code][:8])
        actual=input('États UI Find It et Fix It (ex. unsolved blocked) : ').strip().lower().split()
        if actual!=list(expected):raise SystemExit('Mapping non confirmé : aucune validation enregistrée.')
    if input('Les challenges désactivés ont-ils été vérifiés comme non disponibles ? (OUI) : ').strip()!='OUI':
        raise SystemExit('Validation annulée.')
    prerequisite=input('Configuration réelle : challenge classique requis ? (required/not_required) : ').strip()
    if prerequisite not in ('required','not_required') or input('Coding activé et politique identique sur les sessions visées ? (OUI) : ').strip()!='OUI':
        raise SystemExit('Validation annulée.')
    if input('Confirmer la revue de toutes les preuves et autoriser la notation de cette image ? (OUI) : ').strip()!='OUI':
        raise SystemExit('Validation annulée.')
    data={'schema_version':1,'application_version':version,'image_id':image,'coding_enabled':True,
          'classic_prerequisite':prerequisite,'reviewed_cases':{str(k):list(v) for k,v in mapping.items()},
          'reviewed_attempt_ids':args.attempt_ids}
    path=ROOT/'config'/REVIEW_FILE
    if path.exists():raise SystemExit('Une validation existe déjà ; archivez-la avant remplacement.')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('Validation enregistrée :',path)
    print('Actualisez le Dashboard. En cas de modification de la configuration Juice Shop, retirez ce fichier et refaites la revue.')

if __name__=='__main__':main()
