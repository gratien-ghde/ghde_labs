# Sprint 03 — Correctif SQLite sous Windows

Le test de migration ouvrait deux connexions avec `with sqlite3.connect(path) as db:`. Ce gestionnaire de contexte gère la transaction mais ne ferme pas la connexion. Sous Windows, cela peut empêcher la suppression de la base temporaire.

Les deux ouvertures utilisent désormais `with closing(sqlite3.connect(path)) as db, db:` afin de conserver la gestion des transactions et de fermer les connexions explicitement. Les assertions sont inchangées. Aucun code applicatif ni base existante ne sont modifiés.

Depuis la racine du dépôt, relancer `python -m unittest discover -s tests/unit -v` avec le Python du venv.
