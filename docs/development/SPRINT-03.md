# Sprint 03 — Docker Backend (v0.3.0-dev)

## Objectif

Transformer une session SQLite existante en projet Docker Compose individuel. Le moteur ne connaît aucun service pédagogique en dur. Il découvre les services et accès via le manifeste et le Compose validé. Le lab OT-001 reste un prototype terminal seulement ; AppSec n'a pas encore son Compose.

## Intégration (PowerShell, depuis le dépôt)

Avant extraction, vérifier `git status` et sauvegarder les modifications locales. Arrêter les commandes GHDE en cours et sauvegarder la base (aucune écriture concurrente) :

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
Copy-Item .\runtime\ghde-labs.sqlite3 .\backups\ghde-labs-before-s03.sqlite3
```

Extraire le contenu du ZIP à la racine du dépôt. Le patch remplace `pyproject.toml`, `storage.py`, `cli.py` et le `compose.yaml` OT-001. Il ajoute `docker_backend.py`, `session_manager.py`, ce document et les tests. Il ne contient pas la base SQLite ni le Dockerfile du terminal. Relancer :

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e .
& $py -m unittest discover -s tests/unit -v
& $py -m ghde_labs session list
```

La migration SQLite v1 -> v2 ajoute `session_resources` sans modifier les UUID, identités ni attributions. Le fichier `operations.sqlite3` dans runtime sert de verrou local entre commandes de cycle de vie. Ne pas supprimer ce fichier pendant l'exécution. Les deux fichiers restent hors Git. Ne pas revenir au code v0.2 avec la base migrée sans restaurer la sauvegarde.

## Test d'une session existante

```powershell
# Vérifier que le moteur Docker local est actif
 docker context ls
 docker compose version
$sid = '95958d6b-bd56-4524-8c21-ef96fd0ac290'
& $py -m ghde_labs session inspect $sid
& $py -m ghde_labs session provision $sid
& $py -m ghde_labs session access $sid
```

Utiliser l'URL retournée (port dynamique). Le projet s'appelle `ghde-s-95958d6bbd5645248c21ef96fd0ac290`. Les ports de l'ancien Compose manuel ne sont plus fixés par GHDE_TERMINAL_PORT ; pour un lancement manuel, utiliser `docker compose -p ghde-ot001-dev -f labs/GHDE-OT-001/compose.yaml port workstation 7681`. Le projet manuel existant peut coexister, mais on peut l'arrêter avec `docker compose -p ghde-ot001-dev -f labs/GHDE-OT-001/compose.yaml down` pour éviter de confondre les instances.

```powershell
& $py -m ghde_labs session provision $sid  # relance sans doublon
& $py -m ghde_labs session stop $sid
& $py -m ghde_labs session start $sid
& $py -m ghde_labs session reset $sid --yes   # efface les données de cette session
& $py -m ghde_labs session access $sid        # URL potentiellement différente
& $py -m ghde_labs session destroy $sid --yes # conserve l'attribution SQLite, supprime les ressources
& $py -m ghde_labs session provision $sid    # recrée la même session logique
```

## Deux participants avec le même lab

Importer un second groupe de test distinct ; cela ne change pas les trois sessions actuelles :

```powershell
& $py -m ghde_labs group import --file config/sprint03-demo.example.json
& $py -m ghde_labs session list
```

Copier les deux UUID du groupe `sprint03-demo`, provisionner chacun, ouvrir les deux URL et créer un fichier dans l'un des terminaux. Vérifier que le fichier est absent de l'autre. Arrêter puis réinitialiser une seule session et vérifier que l'autre reste accessible. Vérifier les réseaux et sous-réseaux dans la sortie `inspect`. Ce test valide la séparation fonctionnelle, pas une frontière de sécurité contre un adversaire.

## Contrat Compose de ce sprint

- Un projet unique déterministe par UUID de session ; aucun `container_name` fixe.
- Ports déclarés dans `lab.yaml` = ports TCP publiés dans Compose. Syntaxe longue : `target: 7681`, `host_ip: 127.0.0.1`, `protocol: tcp`, sans `published`. Docker alloue les ports hôte.
- Réseaux bridge et volumes nommés appartenant au projet, sans réseaux ou volumes externes ni IPAM explicite. Docker attribue les sous-réseaux. Pas de bind mount, mode privileged ou réseau hôte. Ces contraintes évolueront pour OT-001.
- Une réplique par service ; tous les services doivent être des processus longs, sains si healthcheck déclaré. Compose v2 avec `config --format json`, `ps --format json` et `up --wait`.
- Les fichiers du catalogue sont des artefacts de confiance gérés par l'administrateur, pas des fichiers soumis par les clients. Aucune exécution de hooks à ce stade.
- La signature de la configuration Compose résolue est stockée. Une modification de configuration après provision nécessite de restaurer la version précédente pour supprimer proprement les ressources, puis redéployer. Ce n'est pas une signature des images Docker ni un verrouillage immuable des versions.
- Les URL sont découvertes après démarrage. `access` vérifie l'état observé ; `session list` montre le dernier état enregistré. Pas de moniteur en arrière-plan.

## Échec et reprise

Une erreur Docker pendant une opération enregistre `ERROR` et `last_error` ; des ressources partielles peuvent rester. Consulter `session inspect` et `docker compose -p <projet> -f <compose> ps -a`. Corriger le problème puis relancer `provision` (non destructif pour les conteneurs existants) ou `destroy --yes` (destructif, ciblé). Si le processus Python est interrompu, un état intermédiaire peut rester ; vérifier qu'aucune commande Docker n'est encore active avant de réessayer. Ne jamais utiliser un prune global pour nettoyer une session. Garder le même moteur Docker local pour tout le cycle de vie.

## Validation et limites

Le jeu de tests du dépôt couvre le Core et le backend Docker avec un simulateur des commandes Docker. Le dashboard ajoute ses propres tests dans `test_sprint035_dashboard.py`. La migration d'une base v1 et le cycle de vie simulé sont couverts. Le runtime Docker n'est pas disponible dans l'environnement de génération : le test réel reste à effectuer sur Windows. Aucun test de charge ou d'intrusion réalisé. Les ports loopback ne sont pas un contrôle d'accès individuel ; conserver un Docker Engine à jour, les labs en local, sans utilisateurs non fiables ni publication Internet. Les conteneurs partagent le noyau ; les sorties réseau ne sont pas filtrées. Quotas de ressources du terminal conservés. Isolation commerciale Proxmox, authentification, quotas de durée, comptes WebGoat et intégration Moodle restent à développer.

## Validation Git

```powershell
git status
git diff
git add pyproject.toml src/ghde_labs labs/GHDE-OT-001/compose.yaml tests/unit/test_sprint03_backend.py docs/development/SPRINT-03.md config/sprint03-demo.example.json
git commit -m "feat(backend): manage isolated local compose projects per session"
```

Prochain sprint : migration AppSec V2.4 (Juice Shop, WebGoat/WebWolf, comptes et progression), après validation du backend sur le moteur Docker réel.
