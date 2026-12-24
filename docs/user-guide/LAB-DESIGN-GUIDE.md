# Guide de conception d'un lab

Le concepteur maintient les manifestes, images et contenus. Le formateur les exploite sans modifier le Python. Les examples suivants sont des configurations proposées pour un nouveau lab, non des fichiers à écraser dans APPSEC/OT. Travailler dans une branche Git.

## 0. Installer le poste concepteur

Le concepteur utilise le même cœur GHDE-Labs que le formateur. Python >= 3.10 et Docker Desktop (moteur Linux) doivent être installés au préalable ; partir du dépôt complet, pas d'un export participant. Le script dédié ajoute les dépendances de tests, contrôle Docker et vérifie le catalogue. Il lance les tests unitaires Python par défaut, et le test JavaScript si Node.js est présent.

```powershell
cd C:\dev\ghde_labs
.\install-designer.ps1
```

Choisir un Python déjà installé (par exemple Python 3.15 si ses dépendances sont disponibles) et préparer les images d'un lab :

```powershell
.\install-designer.ps1 -PythonVersion '3.15' -PrepareLabs GHDE-APPSEC-001
```

Installer Pandoc (si absent) et régénérer les trois manuels :

```powershell
.\install-designer.ps1 -InstallPandoc -GenerateDocumentation
```

Les installations Python et Docker restent à réaliser séparément. Pandoc n'est installé sur le système que si -InstallPandoc est demandé. Graphviz est facultatif et doit déjà être installé si on demande la régénération des diagrammes.

| Option | Utilité |
|---|---|
| -PythonVersion / -PythonExe | Choix du Python lors de la création du venv ; réutilisation d'un venv valide |
| -Proxy / -Wheelhouse | Proxy pip ou installation locale depuis des wheels compatibles ; options exclusives |
| -PrepareLabs GHDE-APPSEC-001 | Préparer les images manquantes |
| -BuildLabs GHDE-APPSEC-001 | Reconstruire explicitement les images construites par le lab |
| -SkipTests | Ne pas relancer les tests |
| -SkipDockerCheck | Installation logicielle sans validation du runtime ; incompatible avec les actions images |
| -InstallPandoc | Installer Pandoc via Winget si absent |
| -GenerateDocumentation | Régénérer les trois manuels HTML à partir du Markdown |
| -RegenerateDiagrams | Régénérer également les PNG avec Graphviz (dot) et le HTML |

Les options -PrepareLabs et -BuildLabs peuvent être combinées ; la construction explicite précède la préparation des images manquantes. Sans elles, aucune image n'est modifiée. Une reconstruction ne remplace pas automatiquement les conteneurs existants : collecter les travaux avant tout reprovisionnement. Lors d'un changement de PC, copier les sources et recréer .venv, ne pas copier un environnement virtuel. Arrêter les serveurs avant une mise à jour des dépendances. Les scripts ne créent ni groupes, ni sessions et ne suppriment pas runtime.

Test rapide des installateurs PowerShell (syntaxe et orchestration simulée, sans appel réseau/Docker ni modification de .venv réelle) :

```powershell
.\tests\windows\test-installers.ps1
```

## 1. Structure d'un lab

```text
labs/GHDE-DEV-001/
├── lab.yaml
├── compose.yaml
├── learning.yaml
├── README.md
├── ressources/
└── correction/
```

Le catalogue découvre les définitions sous labs. Un identifiant respecte GHDE-<CATÉGORIE>-<3 chiffres>. La version est semver, éventuellement suffixée draft. Les champs runtime actuels sont docker-compose : le backend Proxmox n'est pas implémenté.

Exemple lab.yaml minimal :

```yaml
schema_version: 1
id: GHDE-DEV-001
version: 0.1.0-draft
status: development
title: Initiation au développement sécurisé
runtime: docker-compose
compose_file: compose.yaml
services: [workstation]
access:
  - {service: workstation, port: 7681, type: terminal}
  - {service: workstation, port: 7682, type: editor}
```

Prendre comme base compose.yaml du lab OT actuel (seul workstation, montages de ressources, limites et healthcheck). Adapter le nom de bannière GHDE_PARTICIPANT_NAME, pas les noms de projet Docker qui sont attribués par le manager. L'image actuelle est ghde-terminal:0.2.2-dev.

## 2. Contrat Compose

- Publier uniquement les ports déclarés dans access, sur 127.0.0.1 avec port hôte dynamique.
- Conserver les limites CPU, mémoire et pids, cap_drop ALL et no-new-privileges lorsque compatible.
- Ne pas introduire privileged, Docker socket, host networking, montages sensibles ni noms de conteneur fixes.
- Monter ./ressources en lecture seule sur /opt/ressources, ne pas monter correction.
- Prévoir healthchecks et images construites/pullées explicitement. Les versions latest existantes ne sont pas un verrou de reproductibilité.
- Ne pas imposer des sous-réseaux identiques pour chaque projet sur le même moteur. Les réseaux OT de référence du manifeste sont une intention, pas une topologie déjà active.

Pour des services additionnels, déclarer les ports d'accès nécessaires et vérifier le comportement du proxy avec ses origines distinctes. Les réseaux entre services doivent rester confinés. Le code de validation runtime n'est pas une politique de sécurité complète contre des Compose non fiables ; seuls des manifestes de confiance sont autorisés.

## 3. Définir les profils de collecte

Un profil dans `learning.yaml` déclare les données que GHDE-Labs peut recueillir. Le champ `exercises` et les IDs restent historiques. Il n’est pas une consigne de TP ni une grille de notation. Ne pas modifier ce manifeste pour une simple instruction à l’apprenant : sa définition canonique sert au contexte des relevés. Les futures activités descriptives auront leur propre contrat après validation de la revue. Voir [modèle conceptuel](../architecture/DOMAIN-MODEL.md) et [contrats YAML champ par champ](../architecture/YAML-CONTRACTS.md).

Exemple learning.yaml pour le nouveau lab ci-dessus :

```yaml
schema_version: 1
lab_id: GHDE-DEV-001
lab_version: 0.1.0-draft
learning_version: 0.1.0-draft
exercises:
  - id: DEV-TP01
    title: Analyse et correction d'un programme
    description: Déposer les travaux dans le workspace.
    max_score: 20
    collectors:
      - id: source
        type: directory
        service: workstation
        path: /home/student/workspace/projects/TP01
      - id: report
        type: file
        service: workstation
        path: /home/student/workspace/livrable/rapport.txt
        format: text
      - id: manual-review
        type: manual
        description: Analyse du code et du rapport par le formateur.
```

Le champ max_score prépare une saisie de note manuelle CLI ; ce n'est pas un barème d'évaluateur. Les chemins doivent être POSIX, absolus et non racine, sans remontée .. ; les IDs uniques à chaque niveau. Le lab_id et lab_version correspondent au manifeste. Les collecteurs ne créent pas les répertoires ; l'image/entrypoint crée le workspace standard. Les dossiers spécifiques doivent être initialisés par les ressources/consignes ou une image de lab.

L'identifiant GHDE-SYSTEM-WORKSPACE-SNAPSHOT est réservé. La collecte standard ne requiert pas un exercice défini à la main. Utiliser les collecteurs spécifiques pour le détail pédagogique :

| Cas | Définition |
|---|---|
| Fichier résultat | type file, service et path, format informatif |
| Projet complet | type directory, service et path |
| Sortie commande | type command ou test, service, argv liste, user numérique non root |
| Observation HTTP | type api, service, port déclaré, path simple, format |
| Preuve externe | type manual/event |
| Challenge | type progress, provider juice-shop, endpoint déclaré ; une source progress par exercice |

Les tests exécutés dans le conteneur du participant sont des preuves techniques non fiables pour certification automatique. Ne pas enregistrer de secrets ni de commandes arbitraires proposées par les participants.

## 4. Ressources et corrigés

- ressources/ : contenu pédagogique visible initialement, fichiers en lecture seule dans /opt/ressources.
- correction/ : référence privée côté hôte, publication contrôlée dans /opt/correction.
- workspace : production participant isolée des autres sessions ; exchange pour retours, livrable recommandé pour rendu.
- Pour fournir un squelette de projet, placer son contenu dans ressources et demander au participant de le copier vers projects. Ce mécanisme évite de reconstruire l'image pour chaque TP.
- Ne jamais inclure les secrets, clés, corrigés privés ou informations clients dans les images ou un catalogue public.

## 5. Recette de nouveau lab

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m ghde_labs catalog list
& $py -m ghde_labs learning definition GHDE-DEV-001
& $py -m ghde_labs lab prepare GHDE-DEV-001
```

Créer un groupe de test, assigner le lab, provisionner deux participants. Vérifier leurs workspaces distincts et les liens portail, la collecte fichier/répertoire, le partage et le corrigé. Tester le lifecycle après changement de configuration et ne pas incrémenter une version existante sans stratégie pour les sessions épinglées. Modifier learning_version lorsque la définition pédagogique change ; conserver une nouvelle collecte et l'historique ancien.

Exemple opérateur CLI après création d'une session du nouveau lab et production réelle des fichiers :

```powershell
$s = (& $py -m ghde_labs session list | ConvertFrom-Json) |
    Where-Object { $_.lab_id -eq 'GHDE-DEV-001' -and $_.state -eq 'RUNNING' } |
    Select-Object -First 1
if (-not $s) { throw 'Aucune session de test RUNNING' }
$a = & $py -m ghde_labs learning attempt-start $s.id DEV-TP01 | ConvertFrom-Json
if (-not $a.id) { throw 'Tentative non creee' }
& $py -m ghde_labs learning collect $a.id
& $py -m ghde_labs learning attempt-show $a.id
# Facultatif : seulement apres correction humaine
& $py -m ghde_labs learning assessment-add $a.id --score 15 --feedback 'Correction de test'
```

Ce score ne s'affiche pas automatiquement dans le portail. Pour des labs autres qu'APPSEC, pas de configuration d'objectifs graphique spécifique tant qu'un schéma n'est pas enregistré dans assignments.py. Les collecteurs génériques restent utilisables. Le contrat evaluation.yaml est distinct de learning.yaml et du barème historique CLI.

### 5.1 Définir la notation APPSEC

Le format V1, toujours pris en charge, est illustré par cette définition Juice Shop :

```yaml
schema_version: 1
lab_id: GHDE-APPSEC-001
lab_version: 0.1.0-draft

evaluation:
  id: appsec-evaluation
  title: Application Security — Juice Shop
  evaluator: juice_shop
  exercise_id: APPSEC-JUICE-ASSIGNED
  collector_id: juice-progress
  objectives: assigned_challenges
  scoring:
    method: weighted_difficulty
    weights:
      "1": 1
      "2": 2
      "3": 3
      "4": 4
      "5": 5
      "6": 6
  passing_threshold: 70
  publication:
    mode: manual
```

Pour juice_shop : Les identifiants de lab, version, exercice et collecteur doivent correspondre à la définition APPSEC. Les méthodes sont weighted_difficulty (1 à 6), equal (tous à 1) ou custom (poids pour chaque niveau entiers de 1 à 1000). passing_threshold est un pourcentage de 0 à 100 ou null. Les paramètres effectifs sont versionnés par le catalogue et l'affectation dans SQLite ; les modifications dashboard ne changent pas le manifeste. Le calcul utilise une preuve officielle et la sélection individuelle. Depuis 05.3.6, la note composite utilise les publications des évaluateurs affectés, avec des poids configurables par participant. Pas d’évaluation automatique du code, des fichiers ou configurations dans ce sprint ; les collecteurs d'artefacts restent indépendants.

### Grille manuelle

Exemple fourni dans `labs/GHDE-OT-001/evaluation.yaml` (à adapter au scénario réel, qui reste en préparation). Chaque critère a un identifiant unique, un titre, une description facultative et un maximum entier entre 1 et 1000. De 1 à 50 critères ; seuil de 0 à 100 ou null.

```yaml
schema_version: 1
lab_id: GHDE-OT-001
lab_version: 0.1.0-draft
evaluation:
  id: OT-MANUAL-RUBRIC
  title: Évaluation pratique
  evaluator: manual_rubric
  passing_threshold: 70
  publication:
    mode: manual
  criteria:
    - id: report
      title: Rapport et justification
      description: Évaluer la clarté et la pertinence du livrable.
      max_points: 30
```

La grille ne déclenche aucun interpréteur, script ou analyse de fichiers. Le concepteur la définit dans le YAML ; le formateur peut la surcharger depuis le catalogue ou l'affectation. Un lab peut déclarer plusieurs instances d’évaluateurs avec le format V2. Pour réutiliser une grille, exporter/importer ses paramètres JSON depuis la configuration du dashboard ; l'import doit être enregistré pour prendre effet.

### Plusieurs évaluateurs par lab

Le manifeste V2 (exemple avec deux instances manuelles ; voir le fichier APPSEC livré pour l'exemple automatique + manuel) :

```yaml
schema_version: 2
lab_id: GHDE-OT-001
lab_version: 0.1.0-draft
default_evaluation_ids: [OT-report]
evaluations:
  - id: OT-report
    title: Rapport technique
    evaluator: manual_rubric
    passing_threshold: 70
    publication: {mode: manual}
    criteria:
      - {id: report, title: Qualité du rapport, max_points: 30}
  - id: OT-architecture
    title: Architecture
    evaluator: manual_rubric
    passing_threshold: null
    publication: {mode: manual}
    criteria:
      - {id: diagram, title: Cohérence du schéma, max_points: 20}
```

De 1 à 20 instances par manifeste. Chaque ID est unique et stable au sein du lab et de sa version ; plusieurs instances peuvent utiliser le même adaptateur. Les instances ont leurs propres règles, critères, seuil et historique. `default_evaluation_ids` est une liste, potentiellement vide. Les affectations sans sélection explicite héritent des valeurs YAML ; une sélection enregistrée ne reçoit pas automatiquement de nouvelles instances. Le format V1 signifie une seule instance sélectionnée par défaut. Ne pas réutiliser un ID historique pour un autre évaluateur.

## 6. Catalogue livré

GHDE-APPSEC-001 : Secure Development 0.1.0-draft, development, learning 0.3.2-draft. Workstation, Juice Shop, WebGoat/WebWolf. Exercices actifs evidence, collecte demo (chemins ghde-work à créer), workspace demo, catalogue Juice Shop, intro et assigned. Les entrées WebGoat historiques du YAML ne sont plus actives.

GHDE-OT-001 : Segmentation IT/OT 0.1.0-draft, planned, learning 0.2.0-draft. Manifeste de topologie cible IT/DMZ/OT avec firewall/DMZ/PLC, mais Compose n'instancie que workstation. OT-SEGMENTATION collecte workspace et preuve manuelle ; aucun évaluateur réseau.

L'état ready dans un manifeste ne constitue pas un feu vert de production.
