# Interfaces opérateur et HTTP

**Compatibilité 05.4.0 :** les noms historiques exercise et attempt sont conservés dans toutes les signatures. Voir [vocabulaire](DOMAIN-MODEL.md). Les libellés de l’interface n’induisent aucun nouveau contrat API.

## 1. CLI

Depuis la racine : `python -m ghde_labs` (ou ghde-labs après installation editable). Sous Windows substituer `& $py -m ghde_labs`. Option globale --root avant la commande pour préciser le dépôt. --help existe sur chaque niveau.

| Commande / sous-commande (après python -m ghde_labs) | Effet |
|---|---|
| catalog list | Catalogue chargé |
| status | Comptes participants/groupes/sessions |
| group import --file chemin [--dry-run] | Import JSON, preview sans écriture |
| lab prepare LAB_ID | Images manquantes |
| lab pull LAB_ID | Images externes manquantes |
| lab build LAB_ID | Build des images de services |
| session list | Sessions |
| session inspect SESSION_ID | Analyse runtime et config |
| session access SESSION_ID | Accès locaux effectifs |
| session provision/start/stop SESSION_ID | Cycle de vie (choisir une action) |
| session reset/reprovision/destroy SESSION_ID --yes | Destruction de données explicitement acceptée |
| dashboard [--port 8765] [--deployment fichier] | Dashboard privé |
| participant-portal [--deployment fichier] | Serveur participant |
| deployment lan-plan --ip IP --cidr CIDR [--port 8766] [--portal-host nom] [--app-domain suffixe] [--output fichier] | Brouillon LAN |
| deployment check [--deployment fichier] [--live] | Diagnostic réseau |
| learning definition LAB_ID | Définition des profils de collecte active |
| learning attempt-start SESSION_ID EXERCISE_ID | Crée tentative |
| learning attempt-list SESSION_ID | Historique |
| learning attempt-show ATTEMPT_ID | Détail |
| learning event-add ATTEMPT_ID EVENT_TYPE --file fichier | JSON fourni par formateur |
| learning artifact-add ATTEMPT_ID --path chemin [--label titre] | Copie fichier/dossier hôte |
| learning artifact-export ARTIFACT_ID --output chemin | Export vérifié, sans écrasement |
| learning collect ATTEMPT_ID [--collector COLLECTOR_ID] | Collecte sur tentative |
| learning assessment-add ATTEMPT_ID --score N [--feedback texte] | Score manuel si max_score défini |
| learning correction-list LAB_ID | Liste corrections privées |
| learning correction-release --session-id SESSION_ID --yes [--file nom] [--released-by nom] | Publication explicite |
| learning correction-release --group-id GROUP_ID --lab-id LAB_ID --yes [--file nom] [--released-by nom] | Diffusion au groupe pour le lab |
| learning correction-history [--session-id ID] [--group-id ID] [--lab-id ID] [--limit N] | Audit correction |

Pour les commandes destructives, ne jamais recopier un UUID d'un exemple. Utiliser le résultat de session list. Pour correction-release chaque --file peut être répété. Sans --file, la publication inclut tous les fichiers éligibles.

## 2. Interfaces HTTP

Le dashboard écoute uniquement sur loopback. Les routes /api/v1 sont internes à l'administration ; OpenAPI, Swagger et ReDoc sont désactivés. Les endpoints participant et gateway sont séparés. Les routes historiques non scoping existent mais ne sont pas à utiliser pour une nouvelle invitation. Les listes suivantes inventorient les décorateurs du code, pas un SDK ni une documentation exhaustive des corps de requête. Se reporter aux modèles/validations et tests du module correspondant. Ne pas transformer ces routes locales en API publique.


### routes/catalog_management.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/labs/{lab_id}` | `lab_page` |
| GET | `/api/v1/labs/{lab_id}` | `detail` |
| GET | `/api/v1/labs/{lab_id}/manifest` | `manifest` |
| GET | `/api/v1/labs/{lab_id}/images` | `images` |
| POST | `/api/v1/labs/{lab_id}/prepare` | `prepare` |
| POST | `/api/v1/labs/{lab_id}/pull` | `pull_missing` |
| POST | `/api/v1/labs/{lab_id}/images/{service_name}/pull` | `pull_image` |
| POST | `/api/v1/labs/{lab_id}/images/{service_name}/rebuild` | `rebuild_image` |
| POST | `/api/v1/labs/{lab_id}/build` | `build` |
| GET | `/api/v1/operations` | `list_operations` |
| GET | `/api/v1/operations/{operation_id}` | `get_operation` |
| GET | `/api/v1/operations/{operation_id}/logs` | `logs` |

### routes/dashboard.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/` | `dashboard` |
| GET | `/api/v1/overview` | `api_overview` |
| GET | `/api/overview` | `api_overview` |
| GET | `/api/v1/health` | `health` |
| GET | `/health` | `health` |

### routes/groups.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/groups` | `page` |
| GET | `/api/v1/groups` | `list_groups` |
| POST | `/api/v1/groups` | `create_group` |
| POST | `/api/v1/groups/import/preview` | `preview` |
| POST | `/api/v1/groups/import` | `import_group` |
| GET | `/api/v1/groups/appsec/catalogue` | `appsec_catalogue` |
| POST | `/api/v1/groups/{group_id}/appsec/preset` | `appsec_preset` |
| POST | `/api/v1/groups/{group_id}/appsec/assign` | `appsec_assign_group` |
| POST | `/api/v1/groups/{group_id}/participants/{participant_id}/appsec` | `appsec_session` |
| GET | `/api/v1/groups/{group_id}` | `detail` |
| PATCH | `/api/v1/groups/{group_id}` | `rename_group` |
| DELETE | `/api/v1/groups/{group_id}` | `delete_group` |
| POST | `/api/v1/groups/{group_id}/participants` | `add_participant` |
| PATCH | `/api/v1/groups/{group_id}/participants/{participant_id}` | `rename_participant` |
| DELETE | `/api/v1/groups/{group_id}/participants/{participant_id}` | `remove_participant` |
| POST | `/api/v1/groups/{group_id}/participants/{participant_id}/labs` | `assign` |
| GET | `/api/v1/labs/{lab_id}/learning-options` | `learning_options` |
| GET | `/api/v1/groups/{group_id}/assignments/{session_id}/history` | `assignment_history` |
| POST | `/api/v1/groups/{group_id}/learning-configurations` | `configure_learning` |
| POST | `/api/v1/groups/{group_id}/learning-assignments` | `assign_learning` |
| POST | `/api/v1/groups/{group_id}/assignments/{session_id}/withdraw` | `withdraw` |
| POST | `/api/v1/groups/{group_id}/assignments/{session_id}/restore` | `restore` |

### routes/labs.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/labs` | `labs_page` |
| GET | `/api/v1/labs` | `api_labs` |
| GET | `/api/labs` | `api_labs` |

### routes/learning.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/learning` | `page` |
| POST | `/api/v1/learning/juice-catalogue/refresh` | `refresh_juice_catalogue` |
| GET | `/api/v1/learning/groups/{group_id}/labs/{lab_id}/pedagogical-progress` | `pedagogical_progress` |
| GET | `/api/v1/learning/groups/{group_id}/labs/{lab_id}` | `overview` |
| GET | `/api/v1/learning/groups/{group_id}/labs/{lab_id}/corrections` | `corrections` |
| GET | `/api/v1/learning/sessions/{session_id}` | `session` |
| GET | `/api/v1/learning/sessions/{session_id}/attempts/{attempt_id}` | `attempt` |
| GET | `/api/v1/learning/groups/{group_id}/labs/{lab_id}/progress/{exercise_id}` | `progress` |
| GET | `/api/v1/learning/sessions/{session_id}/attempts/{attempt_id}/progress` | `progress_detail` |
| POST | `/api/v1/learning/progress/export` | `export_progress` |
| GET | `/api/v1/learning/groups/{group_id}/labs/{lab_id}/artifacts?session_id=…&page=1` | Métadonnées paginées (50), filtre session facultatif, dashboard privé |
| GET | `/api/v1/learning/sessions/{session_id}/artifacts/{artifact_id}/download` | `artifact` |
| POST | `/api/v1/learning/export` | `export` |
| POST | `/api/v1/learning/archive/export` | ZIP technique V1 restaurable (sessions sélectionnées) |
| POST | `/api/v1/learning/archive/pedagogical/export` | ZIP lisible hors ligne, privé formateur ; corps group_id, lab_id, session_ids, contents (workspace, resources, corrections, evaluations, artifacts) ; même origine ; non restaurable |
| POST | `/api/v1/learning/archive/evaluations/export` | JSON de toutes les évaluations des sessions sélectionnées, avec contexte, critères, preuves référencées et transitions ; non restaurable |
| POST | `/api/v1/learning/groups/{group_id}/labs/{lab_id}/archive/import` | Restauration same-origin, corps application/zip, identités existantes |
| POST | `/api/v1/learning/sessions/{session_id}/artifacts/{artifact_id}/delete` | Suppression confirmée, preuve d’évaluation protégée |
| POST | `/api/v1/learning/collect` | `collect` |
| POST | `/api/v1/learning/workspaces/collect` | `collect_workspaces` |
| POST | `/api/v1/learning/workspaces/export` | `export_workspaces` |
| POST | `/api/v1/learning/corrections/release` | `release` |
| POST | `/api/v1/learning/documents/send` | `send_documents` |

### routes/messaging.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/messages` | `page` |
| GET | `/api/v1/messages/summary` | `summary` |
| GET | `/api/v1/messages/groups/{group_id}` | `conversations` |
| GET | `/api/v1/messages/groups/{group_id}/history` | `history` |
| GET | `/api/v1/messages/groups/{group_id}/settings` | `get_settings` |
| POST | `/api/v1/messages/groups/{group_id}/settings` | `configure` |
| POST | `/api/v1/messages/groups/{group_id}/send` | `send` |
| POST | `/api/v1/messages/groups/{group_id}/read` | `read` |

### routes/evaluation.py

Routes privées du dashboard, sous le préfixe `/api/v1/evaluation`. Les mutations utilisent la protection same-origin existante et le jeton de version des règles ; Le serveur calcule le résultat ; pour la grille manuelle le formateur transmet uniquement les points par critère, commentaires et références de preuves.

| Méthode | Route relative au préfixe | Rôle |
|---|---|---|
| GET / POST | `/labs/{lab_id}?evaluation_id=...` | Règles par instance, première instance par défaut (compatibilité V1) |
| GET | `/labs/{lab_id}/instances` | Instances déclarées et règles |
| GET / POST | `/sessions/{session_id}/selection` | Lecture et mise à jour des instances affectées, jeton de version |
| GET / POST | `/sessions/{session_id}/configuration?evaluation_id=...` | Règles effectives / surcharge de l’affectation |
| GET | `/groups/{group_id}/labs/{lab_id}` | Synthèses par instance avec dernier brouillon et publication |
| GET | `/groups/{group_id}/labs/{lab_id}/composite-progress` | Indicateurs de suivi et pondérations de progression |
| GET / POST | `/sessions/{session_id}/progress-weights` | Poids de suivi, révision/token ; sans modification des notes |
| GET | `/groups/{group_id}/labs/{lab_id}/composite-grades` | Notes composites, publications applicables et statuts |
| GET / POST | `/sessions/{session_id}/grade-weights` | Poids de note, révision/token ; sans modification du suivi |
| POST | `/evaluate` | Déclenchement asynchrone automatique, cibles explicites |
| GET / POST | `/sessions/{session_id}/manual-results?evaluation_id=...` | Grille, brouillon et choix de preuves / nouvelle révision manuelle (jeton de contexte et ID du dernier résultat attendus) |
| GET | `/sessions/{session_id}/results?offset=0` | Historique paginé |
| GET | `/sessions/{session_id}/results/{result_id}` | Détail et preuve de résultat |
| POST | `/sessions/{session_id}/results/{result_id}/validate` | Validation et feedback |
| POST | `/sessions/{session_id}/results/{result_id}/publish` | Publication finale explicitement confirmée |
| POST | `/sessions/{session_id}/results/{result_id}/publish-partial` | Publication provisoire explicite, indépendante de la validation finale |

### routes/participant_access.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/participant-access` | `page` |
| GET | `/api/v1/participant-access` | `list_access` |
| POST | `/api/v1/participant-access/{session_id}/issue` | `issue` |
| POST | `/api/v1/participant-access/{session_id}/revoke` | `revoke` |

### routes/sessions.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/sessions` | `page` |
| GET | `/api/v1/sessions` | `list_sessions` |
| GET | `/api/v1/sessions/{session_id}` | `detail` |
| GET | `/api/v1/sessions/{session_id}/inspect` | `inspect` |
| GET | `/api/v1/sessions/{session_id}/diagnostics/{service_name}` | `diagnostics` |
| GET | `/api/v1/sessions/{session_id}/access-sheet` | `access_sheet` |
| POST | `/api/v1/sessions/{session_id}/actions/{action}` | `execute` |
| POST | `/api/v1/groups/{group_id}/provision` | `provision_group` |

### participant_app.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/_ghde/health` | `health` |
| GET | `/` | `root` |
| GET | `/participant/` | `page` |
| GET | `/participant/s/{session_id}/` | `session_page` |
| POST | `/participant/api/activate` | `legacy_activate` |
| POST | `/participant/s/{session_id}/api/activate` | `scoped_activate` |
| GET | `/participant/api/session` | `legacy_session` |
| POST | `/participant/api/launch` | `legacy_launch` |
| POST | `/participant/api/logout` | `legacy_logout` |
| GET | `/participant/s/{session_id}/api/session` | `session` |
| GET | `/participant/s/{session_id}/api/evaluation` | Dernier résultat publié par instance, note composite, historique publié paginé (`offset`, 50 résultats) et feedback de la seule session autorisée (aucun brouillon) |
| GET | `/participant/s/{session_id}/api/composite-progress` | Projection des indicateurs par évaluation et globale |
| POST | `/participant/s/{session_id}/api/composite-progress/refresh` | Actualisation directe de suivi, sans évaluation ni publication |
| GET | `/participant/s/{session_id}/api/progress` | `progress` (observation persistée) |
| POST | `/participant/s/{session_id}/api/progress/refresh` | `refresh_progress` (lecture directe, action participant-progress-refresh, objet JSON vide) |
| GET | `/participant/s/{session_id}/api/chat` | `chat_conversations` |
| GET | `/participant/s/{session_id}/api/chat/history` | `chat_history` |
| POST | `/participant/s/{session_id}/api/chat/send` | `chat_send` |
| POST | `/participant/s/{session_id}/api/chat/read` | `chat_read` |
| POST | `/participant/s/{session_id}/api/logout` | `logout` |
| POST | `/participant/s/{session_id}/api/launch` | `launch` |

### gateway.py

| Méthode | Route | Handler |
|---|---|---|
| GET | `/_ghde/activate` | `page` |
| GET | `/_ghde/activate.js` | `script` |
| POST | `/_ghde/activate` | `activate` |
| GET/HEAD/POST/PUT/PATCH/DELETE/OPTIONS | `/{path:path}` | `proxy` |
| WEBSOCKET | `/{path:path}` | `websocket` |

## 3. Conventions

Les opérations longues répondent généralement 202 et le dashboard interroge /api/v1/operations et les logs. Les actions et erreurs sont validées dans les services. Le préfixe scoped /participant/s/{session_id} correspond à la session autorisée par le cookie ; une substitution de UUID ne confère pas d’accès. Les routes gateway sont dépendantes de l’origine applicative. Pour les appels et payloads exacts, lire les handlers listés, application/ et les tests.


### Demandes d'évaluation (05.3.6.3)

- Portail individuel : GET/POST `/participant/s/{session_id}/api/evaluation-requests`, POST `.../evaluation-requests/{request_id}/cancel`. Le serveur détermine la session à partir de la route et du cookie associé ; action JSON de même origine exigée.
- Dashboard privé : GET `/api/v1/evaluation/requests` (filtre facultatif `session_id`), GET `.../requests/summary` (compteur ouvert), POST `.../requests/{session_id}/{request_id}/{review|complete|cancel}`. Motif obligatoire à l’annulation ; validation d’une publication récente lors de complete. GET manual-results accepte le request_id facultatif pour réinclure l’artefact joint dans la grille.
