# GHDE-Labs

**Version du package :** `0.3.0.dev0`  
**État :** prototype local en développement  
**Date de mise à jour :** 18 décembre 2026

GHDE-Labs est le moteur de travaux pratiques de GHDE Formation pour les formations en cybersécurité. Le dépôt sépare le catalogue pédagogique, les images Docker, le cycle de vie des sessions et les futures intégrations Moodle.

## État actuel

- Core Python : catalogue YAML, validation JSON Schema, groupes, participants et sessions.
- Stockage local : SQLite avec import de groupes atomique et idempotent.
- Backend Docker Compose : projets indépendants par session, cycle de vie et contrôles de santé.
- Images : construction explicite par lab ; le provisionnement réutilise les images locales sans `--build`.
- Dashboard privé local : gestion des groupes, participants, affectations et sessions ; opérations asynchrones, diagnostics et historique local. Le serveur écoute uniquement sur `127.0.0.1`.
- Architecture : le dashboard délègue aux services applicatifs et ports d'infrastructure ; SQLite et Docker restent des adaptateurs remplaçables.
- Reprovisionnement : recréation ciblée d'un environnement sans supprimer l'inscription ni l'identité de session ; nettoyage des ressources Docker par labels.

## Catalogue initial

| ID | Intitulé | État dans le manifeste |
|---|---|---|
| `GHDE-OT-001` | Segmentation IT/OT | `planned` — Compose terminal de développement présent |
| `GHDE-APPSEC-001` | Secure Development | `planned` — migration V2.4 non réalisée |

La présence d'un fichier Compose ne signifie pas que le lab est pédagogiquement terminé ou prêt à être commercialisé.

## Installation locale sous Windows

Depuis la racine du dépôt, avec Python 3.10 ou supérieur et Docker Desktop démarré :

```powershell
py -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e ".[test]"
```

Afficher le catalogue et l'état du Core :

```powershell
& $py -m ghde_labs catalog list
& $py -m ghde_labs status
```

Démarrer le dashboard privé :

```powershell
& $py -m ghde_labs dashboard
```

Ouvrir `http://127.0.0.1:8765/` puis arrêter le serveur avec `Ctrl+C`.

Le dashboard permet notamment de gérer les groupes et sessions, de provisionner les labs, d'inspecter les ressources et de suivre les opérations. Il reste strictement local et ne doit pas être rendu accessible sur le réseau ni sur Internet.

## Construction et provisionnement d'un lab

Construire les images d'un lab explicitement, avant de créer les sessions :

```powershell
& $py -m ghde_labs lab build GHDE-OT-001
```

Le provisionnement des sessions utilise ensuite les images déjà construites et ne déclenche pas de build.

Pour recréer l'environnement d'un participant en conservant son groupe, son affectation et son identifiant de session :

```powershell
& $py -m ghde_labs session reprovision <SESSION_ID> --yes
```

Cette opération est destructive pour les données du laboratoire. Elle vérifie d'abord la configuration et la présence des images, supprime uniquement les conteneurs, réseaux et volumes portant le label du projet Docker de la session, puis reprovisionne l'environnement. Les images partagées et les autres participants ne sont pas supprimés. Le dashboard propose la même action dans la page **Sessions**.

## Tests

```powershell
& $py -m unittest discover -s tests/unit -v
```

## Données locales

Les bases SQLite, sauvegardes, fichiers d'environnement et artefacts d'exécution sont stockés localement et exclus de Git. Ne pas partager `runtime/` ou `.venv/` dans une archive de travail : la base peut contenir des identités et des données de formation, et l'environnement virtuel est propre à une machine.

## Sécurité et limites

Ce dépôt reste un prototype local. Les conteneurs partagent le noyau de l'hôte ; l'écoute locale et les réseaux Compose séparés ne constituent pas une frontière de sécurité suffisante pour des utilisateurs publics ou non fiables. Aucune exposition publique n'est autorisée à ce stade.

Avant commercialisation, les contrôles de `docs/security/SECURITY.md` restent bloquants : isolation de production, authentification et autorisation par session, gateway HTTPS/WebSocket, quotas, contrôle des sorties réseau, sauvegardes restaurées, supervision, licences et conformité RGPD.

## Documentation

- [Architecture générale](docs/architecture/ARCHITECTURE.md)
- [Contrat de session](docs/architecture/SESSION-CONTRACT.md)
- [Décisions d'architecture](docs/architecture/ADR-0001.md), [ADR-0002](docs/architecture/ADR-0002.md), [ADR-0003](docs/architecture/ADR-0003.md) et [ADR-0004](docs/architecture/ADR-0004.md)
- [Migration GHDE Cyber Lab V2.4](docs/migration/V2.4.md)
- [Sécurité et critères bloquants](docs/security/SECURITY.md)
- [Sprint 03 — Backend Docker](docs/development/SPRINT-03.md)
- [Sprint 03.5 — Dashboard privé](docs/development/SPRINT-03.5.md)\n- [Sprint 03.5.7 — Reprovisionnement ciblé](docs/development/sprint-03.5.7-reprovision.md)
- [Roadmap](ROADMAP.md)

### Sprint 04.1 — Deployment profiles and application gateway

See [INSTALL-SPRINT-04.1.md](INSTALL-SPRINT-04.1.md) for installation, local gateway validation and the gated private-LAN pilot. Existing local-demo mode is preserved when no `config/deployment.yaml` exists. The online profile is deliberately disabled until production hardening.

## Participant portal isolation — Sprint 05.2.5

Participant invitations now open a session-specific portal path with a path-scoped credential and explicit server-side session checks for application launches. Renew previously activated invitations and close legacy portal tabs before retesting. No image rebuild or reprovisioning required. See [INSTALL-SPRINT-05.2.5.md](INSTALL-SPRINT-05.2.5.md).

## Workstation et gestionnaire de fichiers — Sprint 05.2.9

L'image commune ghde-terminal:0.2.2-dev inclut Vim, Nano, tree et l'éditeur web.
La carte **Éditeur et fichiers** permet les transferts PC ↔ workspace : import
de fichiers/dossiers, navigation, édition UTF-8, glisser-déposer interne,
copier/couper/coller, renommage, suppression confirmée, téléchargement individuel
et ZIP. Le glisser-déposer sortant est proposé sur Chromium selon les capacités
du navigateur ; le téléchargement est disponible en complément. Le terminal,
le gestionnaire et la collecte Learning utilisent le même workspace isolé par
participant. Les ports 7681 et 7682 restent dynamiques et loopback.

Pour la mise à jour, sauvegarder les workspaces avant reprovisionnement.
Le Dockerfile.offline reconstruit l'image à partir de la base locale du sprint
05.2.8 sans téléchargement de paquets ; voir
[INSTALL-SPRINT-05.2.9.md](INSTALL-SPRINT-05.2.9.md).


## Learning foundation — Sprints 05.1 to 05.2.6

GHDE-Labs stores independent learning attempts, observations, trainer-entered grades and immutable artifacts. Docker collectors can capture files, directories, command output and declared HTTP responses. The workstation uses a standard participant workspace (`/home/student/workspace/{exercises,projects,exchange,livrable}`); lab resources are read-only at `/opt/ressources`, while reference corrections remain host-side until the trainer explicitly publishes them into `/opt/correction`. The private Dashboard Learning tab now supports scoped individual/group collection, attempt history, integrity-checked individual/group ZIP downloads, and explicit correction release with audit history. Dedicated **Collect workspace** and **Download workspace ZIP** actions capture and export both workspace and read-only resources, without requiring an exercise definition or nested artifact ZIPs. See [INSTALL-SPRINT-05.2.4.md](INSTALL-SPRINT-05.2.4.md). The trainer can also send local documents to individually selected running participant sessions or an entire selected group/lab; new uploads write directly under workspace/exchange without overwriting existing names, with persistent per-session delivery audit metadata. Latest workspace capture displays verified file counts and a file preview, and portal inspections no longer take the exclusive lifecycle/collection lock. See [INSTALL-SPRINT-05.2.6.md](INSTALL-SPRINT-05.2.6.md). See [INSTALL-SPRINT-05.2.3.md](INSTALL-SPRINT-05.2.3.md). CLI access remains available. See [INSTALL-SPRINT-05.2.2.md](INSTALL-SPRINT-05.2.2.md). Automatic grading and score dashboards remain future work. No Moodle or Internet connection is required for the local trainer workflow. See [INSTALL-SPRINT-05.2.1.md](INSTALL-SPRINT-05.2.1.md), [Sprint 05.2.1 design](docs/development/SPRINT-05.2.1.md), [INSTALL-SPRINT-05.2.md](INSTALL-SPRINT-05.2.md) and [INSTALL-SPRINT-05.1.md](INSTALL-SPRINT-05.1.md).

## Progression Juice Shop — Sprint 05.3.1

La page Learning permet de collecter le catalogue et les challenges résolus sur chaque instance Juice Shop, individuellement ou par groupe, de consulter les observations horodatées et de télécharger un rapport JSON. La sélection des challenges par TP est dans learning.yaml. Il ne s’agit pas de notes ni d’une validation officielle. Pas de Moodle obligatoire ni de reconstruction Docker. Voir [INSTALL-SPRINT-05.3.1.md](INSTALL-SPRINT-05.3.1.md).

## APPSEC — Configuration par affectation (05.3.3)

Le catalogue du lab fournit les valeurs par défaut (tous les objectifs Juice Shop ; WebGoat et WebWolf disponibles sans collecte automatique depuis 05.3.4.2). Dans **Groups & participants**, cocher les labs dans la liste unique
puis **Assign selected labs**, personnaliser chaque affectation APPSEC avec **Configure lab**, ou
appliquer une configuration à plusieurs participants sélectionnés. Il n'y a pas
de gestionnaire de profils nommés. Le mode accompagné reste modifiable à chaud ;
le mode autonome est modifiable en NEW puis verrouillé à la sortie de cet état
et exige des objectifs explicites. Les révisions pédagogiques et les observations
antérieures restent conservées. Les réglages APPSEC 05.3.2 déjà appliqués aux
participants sont préservés ; les anciens défauts de groupe ne sont plus hérités
par les nouvelles affectations normales.

**Remove lab** retire une affectation NEW ou DESTROYED sans supprimer ses
résultats. Les invitations sont révoquées et une restauration explicite est
possible. Pour un lab provisionné, collecter d'abord si nécessaire, puis détruire
l'environnement dans Sessions avant de retirer l'affectation. Les artefacts
collectés restent exportables.

La sélection ne bride pas les menus natifs. WebWolf reste un outil auxiliaire ;
la collecte WebGoat est désactivée depuis 05.3.4.2. Pas de notation ni d'automatisation Moodle dans cet incrément.
Depuis 05.3.3.1, le catalogue Juice Shop est récupérable directement dans
**Configure lab** : lecture de l'image locale configurée, sans démarrage ni
téléchargement, ou récupération depuis une session RUNNING existante en secours.
La liste est mise en cache dans SQLite. Les labs retirés peuvent être recochés
dans la liste. La suppression de participants/groupes nécessite des sessions
NEW ou DESTROYED sans ressources ; les historiques sont alors archivés et
restent exportables dans Learning. Les identifiants archivés sont réservés.
Voir [INSTALL-SPRINT-05.3.3.1.md](INSTALL-SPRINT-05.3.3.1.md).


## APPSEC — Pilotage pédagogique (05.3.4)

Dans Learning, la section **Pedagogical progress** affiche les
observations Juice Shop de chaque affectation, sans note globale. Les seuls résultats agrégés sont les
observations compatibles avec la définition actuelle, et les affectations archivées sont
exclues des totaux du groupe. Sélectionner des participants pour collecter
directement un fournisseur, ou cliquer sur un participant pour consulter la
progression, les travaux et **Configure lab**. Ce dialogue est partagé avec
Groups : aucune configuration dupliquée, aucun redémarrage Docker.

## APPSEC — Collecte Juice Shop et historiques repliables (05.3.4.2)

WebGoat et WebWolf restent disponibles dans le portail participant pour les TP,
sans collecte automatique de leur progression. Learning affiche uniquement le
suivi des challenges Juice Shop ; les exercices WebGoat sont retirés des
nouvelles collectes (dashboard, API et CLI). Les anciennes tentatives,
observations et artefacts restent consultables et exportables.

**Artifacts**, **Attempt history**, **Correction release history** et **Document delivery history** sont repliés par défaut (05.3.4.3). Le compteur est
toujours visible et l'état d'ouverture est mémorisé par session durant la
navigation dans Learning. Les aperçus Files sont également fermés par défaut et le détail des challenges s’ouvre et se ferme avec un seul bouton Show challenges / Hide challenges (05.3.4.4). Le manifeste pédagogique reste inchangé pour
préserver la validité des observations Juice Shop existantes.

Voir [INSTALL-SPRINT-05.3.4.2.md](INSTALL-SPRINT-05.3.4.2.md).



## Portail participant — Ma progression (05.3.4.5)

Le portail personnel affiche les indicateurs de progression Juice Shop, la date
de la dernière collecte du formateur et le détail des challenges (replié). Le
participant ne déclenche pas de nouvelle collecte et ne reçoit ni les données
des autres participants ni les détails techniques du collecteur. Une
observation manquante, périmée ou indisponible n'est pas assimilée à un zéro.

Les scripts PowerShell à la racine du projet démarrent les deux serveurs dans
des consoles distinctes, sans activation préalable du venv :

```powershell
.\start-dashboard.ps1
.\start-participant-portal.ps1
```

Utiliser le même paramètre `-Deployment` dans les deux consoles pour un autre
profil validé (le profil local est le défaut). Voir INSTALL-SPRINT-05.3.4.5.md.


### Disposition du portail participant (05.3.4.6)

Le bloc Environnement occupe toute la largeur. Dans la colonne principale,
Votre parcours pratique précède Ma progression. Mes applications regroupe à droite
les liens disponibles de la session individuelle. Sur les petits écrans,
les applications se placent sous le suivi pédagogique. Les listes d'objectifs
et de challenges détaillés sont repliées par défaut. La collecte et les contrôles
d'accès restent inchangés. Voir INSTALL-SPRINT-05.3.4.6.md.


### Messagerie pédagogique (05.3.4.7)

Onglet Messages dans le dashboard formateur, bouton Chat dans le portail
participant et paramètres dans Groups & participants. Les conversations privées
sont limitées au formateur et au participant concerné ; les discussions de
groupe sont communes aux membres actifs. Les messages et les non-lus sont
persistés indépendamment des sessions Docker ; une invitation valide à une
affectation du groupe reste nécessaire. Les deux canaux sont activés par défaut
et désactivables par groupe. Les messages texte sont actualisés environ toutes
les cinq secondes. Les anciennes pages sont accessibles via Messages précédents.
Pas de pièce jointe, d'envoi Moodle, de chiffrement applicatif des messages ou
de purge automatique. Voir INSTALL-SPRINT-05.3.4.7.md.
