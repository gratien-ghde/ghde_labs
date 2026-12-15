# GHDE-Labs — Sprint 03.5 : couche applicative indépendante

Ce correctif sépare le dashboard HTTP, les services applicatifs et les adaptateurs d'infrastructure.

## Principes

- Le Core reste utilisable sans dashboard.
- `web/` est uniquement un adaptateur HTTP : les routes ne lisent pas SQLite et n'appellent pas Docker.
- `application/` contient les cas d'usage, DTO et ports (`Protocol`), sans dépendance FastAPI, SQLite ou Docker.
- `infrastructure/adapters/` contient les implémentations YAML, SQLite et Docker.
- `wiring.py` sélectionne les adaptateurs du profil local ; `cli.py` assemble l'application avant de lancer Uvicorn.
- Les API de lecture sont versionnées sous `/api/v1` ; les anciennes routes `/api/...` restent des alias temporaires.
- L'état SQLite et l'observation Docker sont affichés séparément. Une consultation ne modifie jamais SQLite.
- L'écoute reste limitée à `127.0.0.1`. Ce correctif n'autorise pas une exposition réseau ou Internet.

## Installation

Depuis la racine du dépôt GHDE-Labs :

1. Arrêter le dashboard avec `Ctrl+C`.
2. Vérifier `git status` et créer une branche si nécessaire.
3. Décompresser cette archive à la racine du dépôt en acceptant le remplacement des fichiers.
4. Lancer les tests :

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m unittest discover -s tests/unit -v
```

5. Démarrer le dashboard :

```powershell
& $py -m ghde_labs dashboard
```

6. Ouvrir `http://127.0.0.1:8765/`.

Aucune migration SQLite n'est requise. Le correctif ne supprime ni ne réinitialise les groupes, participants ou sessions existants. Aucune dépendance Python supplémentaire n'est ajoutée.

## Validation attendue

- Tous les tests unitaires passent.
- Les routes Web ne dépendent pas directement des classes SQLite, YAML ou Docker.
- Le dashboard affiche séparément l'état SQLite et l'observation Docker.
- Une session SQLite `RUNNING` dont le conteneur n'existe plus est signalée `MISSING` avec `MISMATCH`.
- Si Docker est indisponible, l'état runtime apparaît `UNKNOWN` ; il n'est pas faussement interprété comme `STOPPED`.
- Les endpoints `/api/v1/overview`, `/api/v1/labs` et `/api/v1/health` répondent.

## Limites

C'est encore un profil local de développement. Avant une exposition Web : authentification, rôles, CSRF, TLS, audit, stockage PostgreSQL, tâches de fond persistantes, isolation des sessions, quotas, sauvegardes et tests de sécurité sont obligatoires.
