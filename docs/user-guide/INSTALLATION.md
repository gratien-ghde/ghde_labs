# Installation et démarrage

Ce guide concerne la version 05.3.4.10 (correctif de progression participant). Toutes les commandes Windows sont à lancer dans PowerShell depuis la racine du projet. Les commandes Docker supposent un moteur Linux disponible dans Docker Desktop. Aucun Moodle n'est nécessaire.

## 1. Prérequis

- Python >= 3.10 (métadonnées pyproject.toml ; choisir un Python disponible et compatible avec les dépendances). Python 3.13 est un choix raisonnable pour ce prototype ; Python 3.15 n'est pas garanti par la recette.
- Docker Desktop Windows / Docker Engine et plugin Compose v2 sous Linux.
- Espace disque pour les images, couches et artefacts ; RAM suffisante pour les sessions.
- PowerShell 5.1+ pour les scripts fournis ; navigateur récent pour le portail et l'éditeur.

## 2. Installer le poste administrateur/formateur

Sous Windows, le script d'installation dédié est à la racine du dépôt. Python et Docker Desktop doivent déjà être installés ; démarrer Docker Desktop en mode conteneurs Linux. Le script ne modifie pas les paramètres système ni les données runtime. Arrêter les deux serveurs avant de réinstaller ou mettre à jour les dépendances d'une instance active.

```powershell
cd C:\dev\ghde_labs
.\install-trainer.ps1
```

Pour préparer aussi les images nécessaires à un lab (uniquement celles qui manquent) :

```powershell
.\install-trainer.ps1 -PrepareLabs GHDE-APPSEC-001
```

Le script vérifie le moteur Docker et Compose v2, crée ou réutilise .venv, installe le paquet en mode editable sans extras de tests, vérifie les dépendances avec pip check et valide le catalogue. Sans -PrepareLabs, aucune image n'est téléchargée ou construite : l'opérateur pourra utiliser Lab catalog → Prepare ultérieurement.

| Option | Utilité |
|---|---|
| -PythonVersion '3.15' | Sélectionner une version Python déjà installée via py, compatible avec les dépendances ; ne pas effacer un venv existant |
| -PythonExe 'C:\Python315\python.exe' | Choisir le chemin d'un interpréteur lors de la création du venv |
| -Proxy 'http://proxy.example:8080' | Proxy pip autorisé, à personnaliser (Docker Desktop a ses propres réglages) |
| -Wheelhouse 'D:\ghde-wheels' | Installer depuis un dossier local de wheels compatible et complet, sans index PyPI ; prévoir aussi les dépendances de build (setuptools, wheel, etc.) |
| -PrepareLabs GHDE-APPSEC-001,GHDE-OT-001 | Préparer les images manquantes de ces labs |
| -SkipDockerCheck | Installer uniquement Python, sans vérification/installation d'images ; ne pas combiner avec PrepareLabs |

Exemples pour un nouveau PC :

```powershell
.\install-trainer.ps1 -PythonVersion '3.15' -PrepareLabs GHDE-APPSEC-001
.\install-trainer.ps1 -Proxy 'http://proxy.example:8080'
```

La compatibilité de Python 3.15 dépend des versions des dépendances disponibles. Si une .venv existe, elle est conservée ; si elle est invalide ou utilise une version différente de celle demandée, le script s'arrête explicitement. Les options -Proxy et -Wheelhouse sont exclusives. Les téléchargements d'images restent soumis à la connectivité Docker ; un wheelhouse n'implique pas que Docker est hors ligne. Ne pas mettre des identifiants proxy dans le dépôt. Le script ne crée aucun groupe ou session, ne démarre pas le dashboard et ne détruit aucune donnée.

Le participant n'installe rien. À la fin, démarrer séparément dashboard et portail avec les lanceurs de la section 4.

### Installation manuelle de secours

```powershell
cd C:\dev\ghde_labs
Test-Path .\pyproject.toml
py -0p
py -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py --version
& $py -m pip install -e ".[test]"
$env:PYTHONUTF8 = '1'
& $py -m ghde_labs catalog list
& $py -m ghde_labs status
docker version
docker compose version
```

Adapter le chemin au poste. Si plusieurs versions Python sont installées, utiliser explicitement `py -3.13 -m venv .venv` seulement si le lanceur la liste. Une .venv copiée depuis un autre PC n'est pas portable : la recréer avec un Python local après arrêt des processus. Ne pas supprimer runtime. L'activation est facultative puisque $py désigne directement l'interpréteur.

Si l'accès PyPI nécessite un proxy autorisé, ajouter --proxy avec l'adresse administrée ; Docker Desktop a son propre paramétrage proxy pour les pulls/builds. Ne pas inscrire d'identifiants proxy dans Git.

## 3. Préparer les images

```powershell
& $py -m ghde_labs lab prepare GHDE-APPSEC-001
docker images
```

Prepare ne reconstruit pas les images disponibles ; les dépendances externes manquantes sont téléchargées. APPSEC nécessite :

| Service | Image |
|---|---|
| workstation | ghde-terminal:0.2.2-dev |
| juice-shop | bkimminich/juice-shop:latest |
| webgoat | webgoat/webgoat:latest |

Pour reconstruire explicitement l'image workstation (changements éditeur/Dockerfile) :

```powershell
docker build -t ghde-terminal:0.2.2-dev .\images\terminal
```

Si le réseau interdit les téléchargements mais que la base locale 0.2.1-dev existe (avec python3, ttyd, vim, nano, tree), les Dockerfile.offline et Dockerfile.local reprennent cette base, sans apt/npm :

```powershell
docker image inspect ghde-terminal:0.2.1-dev
docker build --pull=false --network=none --build-arg BASE_IMAGE=ghde-terminal:0.2.1-dev -f .\images\terminal\Dockerfile.offline -t ghde-terminal:0.2.2-dev .\images\terminal
```

Vérifier cette base avant toute construction hors ligne ; une ancienne image ne comprenant pas les outils requis échouera. Dockerfile.offline n'installe pas de nouveaux paquets. Une image rebuildée ne remplace pas automatiquement le conteneur déjà créé ; sauvegarder puis Recreate environment si besoin. Pas de rebuild pour la documentation.

Sur le dashboard : Lab catalog → GHDE-APPSEC-001 → images → Prepare/Pull/Build selon les besoins. Une image READY signifie disponible localement, pas validée pédagogiquement.

## 4. Démarrer les deux serveurs

Ouvrir deux fenêtres PowerShell dans le projet :

Fenêtre formateur :

```powershell
.\start-dashboard.ps1
```

Fenêtre participant :

```powershell
.\start-participant-portal.ps1
```

Par défaut les deux scripts utilisent config/deployment.local.example.yaml, donc le mode local avec passerelle. Formateur : http://127.0.0.1:8765/ ; portail : http://localhost:8766/participant/ (l'accès réel se fait avec une invitation).

Sans script :

```powershell
& $py -m ghde_labs dashboard --deployment .\config\deployment.local.example.yaml
```

Dans la seconde fenêtre (redéfinir $py) :

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m ghde_labs participant-portal --deployment .\config\deployment.local.example.yaml
```

Si PowerShell bloque un script, utiliser `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` si la politique de l'organisation le permet, ou lancer directement Python. Ctrl+C arrête le serveur concerné ; pas les sessions Docker.

## 5. Premier groupe de démonstration

Option interface : suivre [Manuel formateur](TRAINER-GUIDE.md). Option CLI :

```powershell
& $py -m ghde_labs group import --file .\config\participants.example.json --dry-run
& $py -m ghde_labs group import --file .\config\participants.example.json
& $py -m ghde_labs session list
```

L'exemple crée formation-001 avec student01 et student02 et des affectations APPSEC/OT. Attention : les IDs d'exemple peuvent déjà exister. Pour tester, préférer un groupe dédié. Sélectionner la session souhaitée dans Sessions et Provision. Générer son invitation ; l'ouvrir dans le navigateur. Le portail serveur doit rester actif mais le participant n'a aucune commande Python ou Docker à exécuter.

## 6. Linux et LAN

Sous Linux, les mêmes commandes Python s'exécutent avec `.venv/bin/python` après `python3 -m venv .venv`. Docker Engine doit être accessible à l'opérateur. Les lanceurs PowerShell sont facultatifs.

Le mode LAN est expérimental et réservé à un réseau de formation isolé. Ne jamais exposer directement le dashboard ou Docker. Le mode online est bloqué.

Pour préparer un LAN filaire ou Wi-Fi, identifier l'interface active et son IPv4 privée :

```powershell
Get-NetIPAddress -AddressFamily IPv4 | Select-Object InterfaceAlias,IPAddress,PrefixLength
$env:PYTHONUTF8 = '1'
& $py -m ghde_labs deployment lan-plan --ip 192.168.50.10 --cidr 192.168.50.0/24 --output .\config\deployment.lan.yaml
& $py -m ghde_labs deployment check --deployment .\config\deployment.lan.yaml
```

Les adresses sont des exemples à remplacer par celles de ton réseau. Configurer le DNS de formation pour portal.ghde.test et *.apps.ghde-labs.test vers l'IP de l'hôte. Vérifier depuis les postes participants. Le DNS/DHCP ne sont pas fournis par GHDE-Labs. Restreindre le pare-feu hôte au réseau de formation, vérifier que les ports et réseaux d'administration, Internet et les autres réseaux ne sont pas accessibles depuis les labs. Le résultat du diagnostic seul ne prouve pas l'isolement.

Uniquement après vérifications effectives, renseigner lan_isolation_verified à true et relancer deployment check. Démarrer les deux serveurs dans deux fenêtres PowerShell avec ce même profil :

```powershell
.\start-dashboard.ps1 -Deployment .\config\deployment.lan.yaml
```

```powershell
.\start-participant-portal.ps1 -Deployment .\config\deployment.lan.yaml
```

Générer de nouvelles invitations pour les participants. Si le test échoue, rester en mode local. Voir [l'architecture réseau](../architecture/NETWORK-ARCHITECTURE.md) pour le contrat de déploiement et les limites techniques.

## 7. Tests

```powershell
& $py -m unittest discover -s tests/unit -v
node tests/js/test_messaging.cjs
```

Node est facultatif pour le test JS ; pas nécessaire à l'exploitation. Les tests unitaires simulent beaucoup d'opérations Docker. Les tests marqués skipped et la recette manuelle doivent être examinés séparément. Voir [diagnostic et recette](TROUBLESHOOTING.md).
