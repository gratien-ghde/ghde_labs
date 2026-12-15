# Sprint 03.5 — Dashboard privé local (premier incrément)

## Objectif

Ajouter une interface d'administration locale en lecture seule au-dessus du Core GHDE-Labs existant. Ce premier incrément valide le démarrage Web, l'accès au catalogue, les indicateurs généraux et les contrôles d'exposition locale. Il ne modifie pas le cycle de vie des sessions.

## Architecture

- FastAPI pour l'application HTTP.
- Jinja2 pour les pages HTML.
- CSS et ressources servis localement, sans CDN.
- Les routes HTTP ne dépendent que des services de requête de `application/`.
- Les ports `LabCatalogPort`, `SessionReadPort` et `RuntimeObservationPort` décrivent les capacités nécessaires.
- Les adaptateurs YAML, SQLite et Docker sont câblés dans `wiring.py`.
- Aucune route ne dépend directement de `SessionRepository`, `CatalogManager`, `DockerBackend` ou `subprocess`.
- L'observation Docker interroge l'état réel des conteneurs Compose et le compare à l'état métier persistant ; elle ne modifie jamais SQLite.
- Uvicorn écoute exclusivement sur `127.0.0.1`.

## Pages et routes du premier incrément

| Route | Usage |
|---|---|
| `/` | Vue d'ensemble, compteurs, état Docker et sessions récentes |
| `/labs` | Catalogue des manifestes |
| `/api/v1/overview` | Données JSON versionnées de la vue générale |
| `/api/v1/labs` | Résumé JSON versionné du catalogue |
| `/api/v1/health` | Vérification locale du catalogue et de SQLite |
| `/api/overview`, `/api/labs`, `/health` | Alias de compatibilité du prototype |

La documentation OpenAPI interactive est désactivée. Les hôtes HTTP autorisés sont `127.0.0.1`, `localhost` et `testserver` (ce dernier uniquement pour les tests). Des en-têtes de sécurité sont ajoutés aux réponses.

## Installation et démarrage sous Windows

Depuis la racine du dépôt :

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e ".[test]"
& $py -m ghde_labs dashboard
```

Ouvrir ensuite `http://127.0.0.1:8765/`. Arrêter le serveur avec `Ctrl+C`.

Pour choisir un autre port local :

```powershell
& $py -m ghde_labs dashboard --port 8766
```

Le serveur n'accepte pas d'option `--host` : il est volontairement lié à la boucle locale dans cet incrément.

## Tests

```powershell
& $py -m unittest discover -s tests/unit -v
```

Les tests Web utilisent le client de test FastAPI via la dépendance optionnelle `httpx` installée avec `[test]`.

## Limites explicites

- Aucune action destructive ou de provisionnement n'est exposée dans l'interface à ce stade.
- Les groupes et participants ne disposent pas encore de pages dédiées.
- Les états métier affichés proviennent de SQLite ; l'état observé Docker est interrogé ponctuellement et affiché séparément.
- Un écart SQLite/Docker est signalé, jamais corrigé automatiquement par une simple consultation.
- Le contrôle Docker est ponctuel à l'ouverture de la vue générale ; aucun polling en arrière-plan n'est ajouté.
- L'écoute locale et le contrôle Host ne remplacent pas une authentification/autorisation pour une future exposition réseau.
- Ne pas exposer ce prototype à Internet ni à des utilisateurs non fiables.

## Indépendance et évolution Web

Le dashboard est un adaptateur de présentation, pas le moteur de GHDE-Labs. Le Core et les services applicatifs restent utilisables depuis la CLI et les futures intégrations sans démarrer FastAPI. Les routes consomment `DashboardQueries` et les ports applicatifs ; le câblage local sélectionne YAML, SQLite et Docker. Les contrats HTTP sont versionnés sous `/api/v1` pour permettre ultérieurement une interface distincte ou une intégration Moodle.

Le profil actuel reste strictement local (`127.0.0.1`). L'exposition réseau ne sera autorisée qu'après ajout de l'authentification, des rôles, de la protection CSRF, du TLS, de l'audit, d'un stockage multi-utilisateur adapté et d'une architecture d'isolation des sessions. Voir [ADR-0004](../architecture/ADR-0004.md).
