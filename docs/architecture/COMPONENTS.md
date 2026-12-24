# Composants et interfaces internes

## 1. Vue du code actif

| Module / chemin relatif à src/ghde_labs | Responsabilité | Interfaces ou éléments clés |
|---|---|---|
| `cli.py`, `__main__.py` | Parseur et commandes opérateur | `python -m ghde_labs`, root configurable |
| `validation.py` | Catalogue et import | CatalogManager, JSON Schema, ValidationError |
| `models.py` | Domaine | Lab, Group, Participant, Assignment, Session, Access, SessionState |
| `storage.py` | DB des sessions | SessionRepository, connect, operation_lock, import_group |
| `backend.py`, `docker_backend.py` | Contrat et exécution Docker | DockerBackend, project_name, validation, découverte et cleanup |
| `session_manager.py` | Orchestration de cycle de vie | SessionManager.execute, running |
| `deployment.py`, `lan.py` | Profil et diagnostic réseau | Deployment.load/validate, contrôle du bind, DNS, bindings |
| `wiring.py` | Composition | build_dashboard_queries, build_session_management, build_learning_engine, build_messaging, etc. |
| `application/dashboard_queries.py`, `ports.py` | Lecture et DTO | catalogue, sessions, observations |
| `application/catalog_management.py` | Image et catalogue | préparation, build, pull |
| `application/group_management.py` | Administration des groupes | import, affectation, retrait, restauration, archive |
| `application/session_management.py` | Cas d'usage session | actions autorisées, inspection, diagnostic |
| `application/operations.py` | Suivi des tâches locales | OperationService ; exécution asynchrone et logs bornés |
| `application/participant_access.py`, `gateway.py` | Accès | invitation, autorisation, ticket et origine |
| `application/learning_management.py` | Learning formateur | collecte, export, envoi, correction |
| `application/progress_management.py`, `participant_progress.py` | Observation de progression | synthèse groupe, observation individuelle filtrée |
| `application/composite_progress.py` | Suivi composite | indicateurs et poids de suivi indépendants |
| `application/composite_grade.py` | Note composite | projection des résultats publiés, poids de note indépendants |
| `application/evaluation_requests.py` | Demandes | file, capture facultative, décision et clôture |
| `application/pedagogical_archive.py`, `pedagogical_report.py`, `learning_archive.py` | Archives | rapport lisible et sauvegarde technique, contrats distincts |
| `application/workspace_export.py` | Export standard | dernière capture complète vérifiée |
| `application/messaging.py` | Chat | validation message, paramètres, contrôle des opérations |
| `infrastructure/adapters/` | Adaptation locale | catalogue, groupes, sessions, Docker, learning, accès, chat |
| `learning/manifest.py`, `models.py`, `engine.py` | Définitions et historique de collecte | LearningCatalog, LearningEngine, enregistrements (attempt), preuves, ancien assessment CLI |
| `learning/repository.py`, `artifacts.py` | Stockage pédagogique | SQLiteLearningStore, FilesystemArtifactStore |
| `learning/collectors.py`, `progress.py` | Collecte | CollectionEngine, normalisation des challenges |
| `learning/assignments.py`, `appsec.py` | Configuration affectée | registre de schémas, révisions et projection des objectifs |
| `learning/evaluation/` | Contrat d’évaluation, registre, règles et résultats | EvaluationEngine, EvaluationCatalog, SQLiteEvaluationStore, JuiceShopEvaluator, ManualRubricEvaluator |
| `learning/workspace.py`, `exchange.py`, `corrections.py` | Flux documentaires | snapshot normalisé, remise de documents, diffusion de corrigés |
| `learning/webgoat*.py` | Ancien collecteur | code conservé ; collecte active WebGoat retirée |
| `integrations/contracts.py` | Contrats futurs | ExternalIdentityRef, ExternalActivityRef, LearningResultRef |
| `web/app.py`, `web/participant_app.py`, `web/gateway.py` | Serveurs HTTP | dashboard, portail, proxy de services |
| `web/routes/`, `web/templates/`, `web/static/` | Interface formateur | REST, HTML, JS, CSS |
| `images/terminal/editor/` (hors package) | Éditeur dans conteneur | serveur Python stdlib, UI native, fichiers workspace |

## 2. Communications

Le navigateur formateur envoie des requêtes HTTP locales au dashboard. Les commandes longues retournent un identifiant d'opération et l'interface interroge le statut. Les services applicatifs délèguent aux adaptateurs ; le manager sérialise les mutations runtime avec un verrou local partagé avec la collecte. Les observations inspect/access évitent ce verrou et vérifient que l'état n'a pas changé durant le contrôle.

Les deux processus utilisent le même répertoire racine. Le portail construit son propre service participant et messaging, lit SQLite, inspecte le runtime pour l'accès et expose seulement la projection autorisée. Depuis 05.3.4.10, ParticipantProgressRefresh interroge directement l'instance Juice Shop autorisée via DockerCollectorRuntime et le normaliseur partagé, sans créer de tentative ou d'artefact. Le GET progress reste une lecture des observations persistées. Le POST progress/refresh accepte uniquement un objet vide et vérifie l'invitation avant et après lecture. La lecture directe est sérialisée avec les opérations locales ; les demandes trop rapprochées (3 secondes) ou concurrentes sont invitées à réessayer.

## 3. Données de configuration

| Objet | Référence | Portée |
|---|---|---|
| lab.yaml | labs/<ID>/lab.yaml | Identité, version, runtime, services, accès |
| compose.yaml | labs/<ID>/compose.yaml | Services, ports, limites, volumes |
| learning.yaml | labs/<ID>/learning.yaml | Profils de collecte (clé historique exercises) et collecteurs |
| evaluation.yaml | labs/GHDE-APPSEC-001/evaluation.yaml, labs/GHDE-OT-001/evaluation.yaml | Définitions d’évaluation, types, barèmes/critères, seuil et sélection par défaut ; facultatif par lab |
| participants.example.json | config/ | Import de groupe (exemple, pas DB) |
| deployment*.yaml | config/ | Adresse de publication et listener |
| schemas/*.schema.json | schemas/ | Validation des manifestes |
| Dockerfile | images/terminal/ | Construction image partagée |

Le catalogue correspond aux fichiers effectivement chargés, non aux anciens exemples de README. Le manifeste d’évaluation est validé par le code de l’adaptateur. Les révisions personnalisées sont stockées dans SQLite et la définition effective est figée dans chaque résultat.

## 4. Frontières d'évolution

Voir le [modèle conceptuel](DOMAIN-MODEL.md) pour les responsabilités, sources de vérité et termes historiques. Pas de module de description des activités pédagogiques dans la baseline.

Le moteur d’évaluation utilise des observations persistées, pas des scores transmis par le navigateur. Le mode de progression directe reste séparé. Le portail expose seulement le résultat publié de sa session autorisée. Les autres évaluateurs pourront étendre le registre sans déplacer le calcul dans le dashboard. L'intégration Moodle utilisera des références externes authentifiées ; le stockage des preuves doit rester indépendant du LMS. La configuration technique, pédagogique et commerciale ne doit pas être mélangée dans Compose.

Voir [inventaire des interfaces](INTERFACES.md) pour les chemins API et la CLI.
