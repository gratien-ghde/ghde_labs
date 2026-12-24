# Modèle de données et persistance

## 1. Emplacements de référence

| Emplacement relatif à la racine | Contenu | Gestion |
|---|---|---|
| `runtime/ghde-labs.sqlite3` | Groupes, participants, sessions, apprentissage, droits et chat | Ne pas modifier à la main |
| `runtime/operations.sqlite3` | Verrou SQLite des opérations locales, timeout 2 s | Ne pas supprimer pendant l'exécution |
| `runtime/learning/artifacts/<uuid sans tirets>.blob` | Copie vérifiée du fichier ou archive ZIP | Conserver avec DB, pas d'édition directe |
| Docker Desktop / Engine | Couches des conteneurs, volumes et réseaux | Gestion via Sessions |
| `labs/<ID>/ressources/` | Fichiers communs au lab | Source catalogue versionnée |
| `labs/<ID>/correction/` | Corrigés privés hôte | Publication explicite, pas Git public |
| `runtime` et catalogues | Sauvegarde indépendante du processus | Voir [maintenance](../user-guide/MAINTENANCE.md) |

Un fichier .blob n'est pas nécessairement un fichier texte : pour un artefact directory il s'agit d'une archive ZIP. Le nom original, le type, la taille et le SHA-256 sont dans SQLite. Utiliser Download ou artifact-export pour récupérer un fichier lisible.

![Relations principales](../diagrams/data-model.png)

## 2. Schéma logique (tables réelles)

Les identifiants historiques exercise et attempt désignent les profils et relevés de collecte. Les colonnes et clés restent inchangées en 05.4.0. Voir [vocabulaire et cardinalités](DOMAIN-MODEL.md).

| Table | Clé et relations | Informations |
|---|---|---|
| participants | id PK | display_name, identité globale |
| groups | id PK | name |
| memberships | (group_id, participant_id) PK | Association groupe/participant |
| sessions | id UUID PK, FK membership, unique groupe/participant/lab | lab/version/backend/état/date |
| session_resources | session_id PK/FK | details JSON : projet, hash, observation, accès |
| withdrawn_lab_assignments | session_id PK/FK | withdrawn_at |
| archived_groups | group_id PK/FK | archived_at |
| archived_memberships | (group_id, participant_id) PK/FK | archived_at |
| participant_access_v1 | session_id PK/FK | empreintes invitation/navigateur, dates, révocation |
| gateway_grants_v1 | (session_id, endpoint) PK | empreintes navigateur/ticket/cookie et expiration ticket |
| teaching_assignment_revisions | (session_id, revision) PK | snapshot JSON, reason, created_at |
| appsec_group_profiles | group_id PK/FK | ancien profil groupe conservé |
| appsec_session_profiles | session_id PK/FK | projection profil APPSEC et webgoat_user, pas de mot de passe |
| appsec_catalogues | provider PK | observed_at, items JSON, source, image_id |
| learning_schema | singleton PK | version composant |
| learning_attempts | id PK, session_id FK, unique session/exercice/number | exercice, version lab/learning, empreinte manifeste, définition figée, numéro, date |
| learning_events | id PK, attempt_id FK | event_type, source, payload JSON, created_at |
| learning_artifacts | id PK, attempt_id FK | name, kind, media_type, sha256, size_bytes, source_bytes, entry_count, label, source, date |
| learning_assessments | id PK, attempt_id FK | score, max_score, feedback, source, created_at |
| learning_correction_releases | id PK, session_id FK, batch_id | identité lab, destination, état, fichiers JSON, erreur, date |
| learning_document_deliveries | id PK, session_id FK, unique batch/session | cible, fichiers JSON, état, erreur, dates |
| evaluation_rule_revisions_v1 | (scope, target, lab_id, lab_version, evaluation_id, revision) PK | Révision du barème, hash manifeste, settings JSON ou null (héritage), date |
| evaluation_results_v1 | id PK, session_id FK, unique session/évaluation/number | Contexte figé (règles, affectation, définition), résultat normalisé, preuve, date |
| evaluation_transitions_v1 | (result_id, state) PK/FK | Validation/publication, date, source, feedback |
| evaluation_archive_origin_v1 | result_id PK/FK | Date d’import ; les brouillons/validations restaurés sont historiques |
| evaluation_selection_revisions_v1 | (session_id, evaluation_id, revision) PK | Sélection enabled et date |
| progression_weight_revisions_v1 | (session_id, revision) PK | selection_token, weights_json, created_at |
| grade_weight_revisions_v1 | (session_id, revision) PK | selection_token, weights_json, created_at |
| evaluation_interim_publications_v1 | result_id PK/FK | Marqueur de publication provisoire |
| evaluation_requests_v1 | ID UUID | Demande, session, définition, contexte, critères, capture et publication associée, état |
| chat_v1_settings | group_id PK/FK | enabled, allow_private, allow_group |
| chat_v1_messages | id entier auto-incrémenté | group_id, channel, target_pid, sender_role/pid/name, texte, dates |
| chat_v1_reads | (group_id, channel, target_pid, reader_pid) PK | last_id, curseur de lecture |

PK = clé primaire ; FK = clé étrangère. Les relations fonctionnelles ne sont pas toutes des FK SQL, notamment les identités de messages. Les tables se créent au besoin. Core `PRAGMA user_version=2` ; learning `learning_schema.version=3` ; extensions additives. Ces versions de stockage sont distinctes du sprint.

## 3. Transactions et cohérence

- Les imports JSON sont atomiques et idempotents ; dry-run s'exécute en mémoire sans créer/modifier la DB réelle.
- SQLite active foreign_keys et utilise des transactions immédiates pour les mutations résolues localement.
- Une tentative fige la définition effective et le hash du manifeste. Une nouvelle collecte dashboard crée une nouvelle tentative.
- L’évaluation enregistre un nouveau résultat par exécution. Le contexte, les critères, les points et le hash de preuve ne sont pas réécrits lors de la validation ou publication. La dernière version publiée demeure accessible même si un brouillon ultérieur échoue.
- La collecte snapshot conserve le SHA-256 et les limites de taille ; l'export vérifie l'intégrité, les chemins et l'inventaire avant restitution.
- Les documents envoyés et corrections publiées gardent un historique de livraison. L'opération Docker elle-même n'est pas une transaction SQLite.
- Les accès et le chat sont liés aux identités/affectations et non aux ports ou conteneurs. Les messages sont en clair dans SQLite ; le curseur de lecture est individuel.
- Les logs d'exécution du dashboard ne sont pas un journal durable complet : l'historique des opérations est en mémoire (100 par défaut), les logs bornés. Les événements learning et historiques de livraison sont durables.

## 4. Historique et limites

Une destruction Docker ne supprime pas les tentatives, blobs, messages ni l'affectation. Une archive de groupe ou membre préserve les données liées ; ce n'est pas une purge RGPD. Aucun mécanisme complet de rétention, archivage externe ou suppression sur demande n'est livré. La sauvegarde doit prendre ensemble métadonnées et blobs. DB et artefacts contiennent des données personnelles et des travaux : protéger accès et rétention.

Sources : `storage.py`, `learning/repository.py`, `learning/artifacts.py`, `learning/assignments.py`, `learning/appsec.py`, `infrastructure/adapters/participant_access.py`, `infrastructure/adapters/messaging.py`.

### Évaluateur manuel

Les révisions de grille et résultats restent dans les tables evaluation_*_v1. Les critères du résultat contiennent earned_points (null = non évalué), comment et artifact_ids. evidence_json porte kind=manual_rubric et une liste de références avec id, nom, tentative et SHA-256 ; une liste vide est valide. Les preuves restent protégées contre la suppression tant qu’un résultat les référence, même un brouillon.

### Sélection des évaluateurs

`evaluation_selection_revisions_v1` : clé (session_id, evaluation_id, revision), état enabled et date. Une modification ajoute une révision de l’instance sans écraser ses barèmes ni notes. L’archive pédagogique conserve les résultats et leurs contextes historiques ; une sauvegarde SQLite reste nécessaire pour restaurer les sélections/règles actives.

## Pondérations indépendantes de suivi et de note

`progression_weight_revisions_v1` : clé (session_id, revision), selection_token, weights_json (null = égalité), created_at. Révision séparée de celle des notes. Le changement de sélection rend une ancienne configuration de poids non applicable ; la projection revient aux poids égaux. Aucune table de résultat composite supplémentaire, aucune table de consigne/livrable.

## Pondérations de note composite (05.3.6)

`grade_weight_revisions_v1` : clé primaire (session_id, revision), sélection pédagogique de référence, dictionnaire JSON des poids (ou null pour les poids égaux), date de révision. Table additive créée à la demande. Les révisions restent dans SQLite ; le résultat composite est une projection des résultats publiés actuels et ne modifie aucun résultat historique. Les archives pédagogiques figent un instantané, les backups techniques V2 sauvegardent les révisions incluses.

## Publications automatiques intermédiaires (05.3.6.1)

`evaluation_interim_publications_v1` : clé primaire `result_id`, référence à `evaluation_results_v1`. Une ligne signale une publication intermédiaire d’une évaluation complète (automatique, ou manuelle depuis 05.3.6.2), associée à une transition `published` avec feedback et sans transition finale `validated`. Le résultat de calcul complet reste immuable. La présence du marqueur distingue une note publiée provisoire d'une note finale ; les anciennes publications sans marqueur restent interprétées selon leur contrat historique. Le format de backup V3 inclut cette table lorsque des marqueurs sont présents, V1/V2 restant importables.

Le sprint 05.3.6.2 ne modifie pas le schéma SQLite. Une grille manuelle entièrement évaluée et publiée provisoirement réutilise la même table de marqueurs. Le calcul historique, les points par critère, les commentaires et les preuves restent immuables. Les grilles manuelles incomplètes déjà publiées restent compatibles.


## Demandes d’évaluation (05.3.6.3)

Table additive `evaluation_requests_v1` : identifiant UUID, session, identifiant d’évaluateur, jeton du contexte, titre et instantané des critères, commentaire, date de demande, numéro de la dernière évaluation à l’envoi (interne), capture workspace facultative (FK artefact), dates de prise en charge et de modification, état `pending | reviewing | completed | cancelled`, résultat publié associé (FK) et motif/acteur de clôture. Un index unique partiel impose une seule demande ouverte par session et évaluateur. Le traitement ne remplace ni brouillon ni résultat. La clôture exige une nouvelle publication du même contexte évaluant tous les critères demandés. Les demandes obsolètes sont signalées ; le formateur peut les annuler avec un motif. Les artefacts de demande sont protégés même après clôture. Limite de 200 demandes par session ; file globale : 100 lignes, demandes ouvertes d’abord.

Les dossiers pédagogiques et l’export JSON historique incluent les demandes. Le format technique de restauration V3 n’est pas étendu dans ce sprint : sauvegarder la base et les artefacts du runtime à l’arrêt pour restaurer intégralement ce workflow.
