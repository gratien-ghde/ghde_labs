# GHDE-APPSEC-001 — Secure Development

Migration V2.4, incrément 04.1 (développement local uniquement). Ce lab déclare trois services et quatre accès : ttyd (7681), Juice Shop (3000), WebGoat (8080) et WebWolf (9090, dans le conteneur WebGoat). Les ports hôte sont dynamiques et liés à 127.0.0.1. Chaque session a son projet Compose, son réseau bridge et ses données propres. Ne jamais exposer ces applications vulnérables sur le LAN ou Internet. La séparation réseau et le filtrage sortant nécessaires à une offre publique ne sont pas validés.

## Préparation des images

Le terminal est partagé avec OT-001. Le bouton Build images de la fiche AppSec lance le build de ce terminal via le backend existant, sans créer de session. Les deux images OWASP sont externes : les télécharger une fois, depuis PowerShell :

```powershell
docker pull bkimminich/juice-shop:latest
docker pull webgoat/webgoat:latest
```

Les références `latest` reprennent celles de la V2.4 ; les versions exactes de l'ancien environnement ne figurent pas dans l'archive. Elles sont provisoires. Ne pas relancer ces pulls ni un build du terminal pendant une recette multi-participants. Le Compose utilise `pull_policy: never` pour ne pas télécharger implicitement de nouvelles images au provisionnement. Une future publication figera les versions/digests et ajoutera une opération de préparation des images externes à l'API.

## Déploiement d'une session existante NEW

Depuis la racine du dépôt, après installation du patch :

```powershell
$py = '.\.venv\Scripts\python.exe'
$sessions = & $py -m ghde_labs session list | ConvertFrom-Json
$sid = ($sessions | Where-Object { $_.group_id -eq 'formation-001' -and $_.participant_id -eq 'student01' -and $_.lab_id -eq 'GHDE-APPSEC-001' }).id
$sid
& $py -m ghde_labs session provision $sid
& $py -m ghde_labs session access $sid
```

Ne lancer `provision` que si `$sid` est l'identifiant unique de la session voulue. S'il n'existe pas, importer `config/participants.example.json` après vérification de son contenu. Le manifeste conserve `0.1.0-draft` pour les sessions NEW déjà enregistrées ; son statut est désormais `development`. Aucune migration SQLite n'est nécessaire.

Les URLs retournées par la CLI sont les URLs de base. Ajouter `/WebGoat/` et `/WebWolf/` aux ports correspondants. Juice Shop et ttyd utilisent `/`. Les liens WebGoat vers WebWolf et les leçons qui génèrent des URLs absolues peuvent nécessiter une adaptation aux ports dynamiques. Utiliser des profils de navigateur différents si plusieurs sessions partagent localhost (les cookies ne sont pas isolés par port). Les comptes WebGoat doivent être créés manuellement lors de cette première recette.

## Recette et limites

- Vérifier le build, les trois images, les trois conteneurs et les quatre accès.
- WebGoat peut demander du temps au démarrage ; en cas d'erreur, consulter les logs du projet puis retenter `provision` après diagnostic. Le délai actuel du backend est 180 s.
- Limites mémoire provisoires : terminal 256 Mio, Juice Shop 1 Gio, WebGoat/WebWolf 2 Gio ; mesurer avec `docker stats --no-stream`. Ces limites ne sont pas des mesures de consommation.
- Les tests couvrent les manifestes, la validation locale des ports, les références d'images, la disponibilité du build via le service applicatif, et la séparation build/provision avec un simulateur. La recette Docker et navigateur reste à réaliser sur Windows.
- Comptes automatiques, suivi pédagogique, exports et CTFd de la V2.4 ne sont pas encore migrés. Le dashboard ne dispose pas encore de gestion des sessions. Les prochaines étapes les raccordent aux services existants, sans logique métier dans le frontend.
