# Contrat générique des évaluateurs — 05.4.2.1, révision 3

## Objet

Learning / Evaluation expose le même ensemble de boutons par couple
**session × evaluation_id**, dans le tableau de groupe et dans les cartes du
participant. L'action Evaluate conserve son nom, quel que soit le mode de
notation, y compris lorsqu'un brouillon ou une demande d'évaluation existe.

| Action | Juice Shop | Rubrique manuelle (reporting, OT, etc.) |
|---|---|---|
| Consult evaluation | Objectifs attribués, clés, barème indicatif | Critères effectifs, maximums, seuil et liste des livrables liés |
| Collect data | Relevé JSON du participant, sans calcul de résultat | ZIP des **fichiers et dossiers réels** liés à l'évaluation, sans note |
| Configure evaluation | Deux éditeurs existants : contenu et barème | Éditeur de grille : critères, maximums, seuil, titre |
| Evaluate | Calcul automatique du brouillon actuel | Éditeur manuel actuel, commentaires, points, preuves collectées |
| Show last observation (carte participant) | Dernière évaluation et détail des challenges/points ; relevé distinct | Dernière évaluation et détail des critères/points/commentaires ; collecte distincte |
| Workflow policy | Politique 05.4.2 | Politique 05.4.2 |

La validation, la publication et les demandes d'évaluation conservent leurs
mécanismes historiques. L'auto-notation n'implique pas l'activation autonome.

## Une seule source de vérité pour les livrables

Le fichier `labs/<lab-id>/pedagogy.yaml` contient **déjà** la structure requise :
activités, references d'évaluations et chemins des livrables. Par exemple,
dans APPSEC :

```yaml
# Extrait de l'activité APPSEC-TP02 existante
deliverables:
  - id: report
    title: Rapport de synthèse
    path: livrable/rapport.pdf
    required: true
evaluations: [appsec-report]
```

Aucun YAML supplémentaire ni champ obligatoire n'est créé. Pour plusieurs
fichiers, ajouter des entrées ; pour un dossier, utiliser par exemple
`livrable/dossier` (sans slash final). Un chemin est relatif à
`/home/student/workspace/` et doit rester strictement sous `livrable/`.
Pas de chemin absolu, motif glob, chemin parent, nom caché ni chemin externe.
L'éditeur détecte le fichier ou dossier réel au moment de la collecte.

Dans Learning → Activities, sélectionner le participant, ouvrir l'activité,
modifier les chemins des Expected deliverables ou ajouter/retirer une entrée,
et vérifier Evaluation references. Enregistrer. Le catalogue n'est pas
modifié ; la révision individuelle s'applique seulement à ce participant.
Restore catalogue defaults rétablit le YAML. Les activités désactivées ou
non liées à l'instance ne sont pas collectées. Une activité liée à plusieurs
évaluations associe ses livrables à chacune de ces instances. Un même chemin
exact est collecté une fois (obligatoire si au moins une référence l'exige).
Les cibles qui se chevauchent (dossier et descendant) ou dont les noms sont
ambigus sont refusées lors de la validation de l'activité. Modifier les
livrables ne modifie pas les critères, leur barème ni les résultats existants.

## Collecte et responsabilités

Le moteur de projection utilise les capacités des adaptateurs du registre
Python et la configuration effective du participant. Le plan de collecte
est distinct du contexte de notation, dont le hash historique est conservé.
Le jeton de collecte lie session, instance, état, règles et plan effectif
(y compris révision des activités et hash du catalogue pour les livrables).
Une modification concurrente est refusée, y compris en fin de collecte.
Une capture déjà effectuée peut rester historisée comme preuve ; elle ne sera
pas téléchargée sous un contexte ayant changé.

Le collecteur générique de livrables est un type interne, utilisable seulement
par une tentative système générée sur le serveur. Aucun service, commande,
port, URL ou chemin libre n'est accepté par la requête de collecte. Il réutilise
le mécanisme de collecte et le magasin d'artefacts immuables (preuve liée à la
session). Le runtime Docker vérifie l'appartenance du conteneur, sa
configuration et l'endpoint local privé de son éditeur de workspace. Il
réutilise le téléchargement de l'éditeur non-root, qui parcourt les chemins
par descripteurs et refuse liens et fichiers spéciaux ; le ZIP reçu est borné
et validé avant staging privé. Aucun nouveau service ou rebuild n'est requis
si le workstation possède déjà l'éditeur du projet.

Collect data pour une rubrique manuelle requiert un workstation RUNNING et
des livrables liés à l'évaluation. Au maximum 30 cibles, 100 Mio de données et
10 000 entrées par collecte ; les cibles restent exactes, sans copie du
workspace entier ni des ressources/corrigés. Un livrable obligatoire manquant
fait échouer la collecte. Un optionnel absent est signalé dans le manifeste
si au moins un livrable est recueilli. Autres erreurs d'accès : échec explicite.
Un dossier est collecté avec son contenu. Les artefacts peuvent être sélectionnés
comme preuves dans l'éditeur manuel existant, sans créer de note.
Le suivi des activités reste descriptif : aucun appel à un collecteur à la
sauvegarde d'une activité.

Le ZIP à télécharger contient `manifest.json` (identité de la session/instance,
révision d'activité, statut et ID de preuve pour chaque cible), puis les
fichiers/dossiers sous leurs chemins relatifs `livrable/...`. Les données
proviennent d'artefacts vérifiés par SHA-256 au moment de l'export.
La grille reste consultable/configurable ; elle n'est pas un livrable.
Pour Juice Shop, le relevé JSON normalisé du collecteur historique reste
inchangé et une nouvelle observation peut rendre un brouillon obsolète.

## Contrat générique et routes

Chaque adaptateur déclare WorkspaceCapabilities (scoring_mode,
evaluation_handler, configuration_editor, content_editor, collection_kind,
collection_format) et implémente :

- describe_content(db, config, plan) : critères ou objectifs à consulter.
- collection_plan(engine, db, row, context) : source de données effective.
- collection_available(row, plan) : prérequis de collecte.
- collect_data(engine, row, context, plan) : preuves uniquement ; pas de
  evaluate, append_result ou transition.
- last_observation(engine, row, config, context, plan) : lecture des preuves
  déjà stockées, avec une enveloppe commune (kind, status, attempt_id,
  observed_at, current, error, data). Aucun accès au runtime.

Can_consult, can_observe, can_collect, can_configure et can_evaluate sont calculés côté
serveur. Le plan et la collecte ne changent pas les permissions existantes.

- GET /api/v1/evaluation/sessions/{session_id}/workspace/{evaluation_id}
  décrit les critères et, pour un évaluateur fichier, les chemins et erreurs
  de collecte. Pas de lecture du runtime.
- GET /api/v1/evaluation/sessions/{session_id}/workspace/{evaluation_id}/observation
  retourne le dernier résultat enregistré (assessment) et le dernier relevé
  indépendant (observation). Les résultats historiques restent consultables
  même si la configuration actuelle est verrouillée ou a changé.
- POST /api/v1/evaluation/sessions/{session_id}/workspace/{evaluation_id}/data
  — même origine, X-GHDE-Action: evaluation-collect-data, corps JSON
  collection_token uniquement. Réponse attachment, nosniff, no-store ;
  JSON (observation) ou ZIP (livrables). Aucun endpoint participant ajouté.

## Lecture du dernier résultat

Le bouton commun Show last observation est placé sous le résumé des résultats
dans la carte de chaque instance. Il affiche d’abord la dernière évaluation
enregistrée, avec critères, points, commentaires, statut et caractère
provisoire/final. Le même composant de présentation est utilisé pour
l'historique. Les données de la dernière tentative de collecte s'affichent
dans une section distincte, repliée par défaut si une note existe ; aucune
note n'est déduite d'une collecte ni d'un livrable manquant.

La recherche du relevé réutilise les tentatives et événements de collecte
existants (strictement par session, exercice et, pour les livrables, ID
d'évaluateur épinglé). Les échecs et données supprimées sont explicites ;
une révision devenue historique reste lisible. Aucune nouvelle table,
aucun changement de mode commercial ni d'API participant. Les nouvelles
formes de preuves ajoutent leur lecteur dans l'adaptateur et, si nécessaire,
leur rendu dans le registre de présentation.

## Règles et mode commercial

Les règles/barèmes et objectifs conservent leurs stores et révisions, ainsi
que le verrouillage des affectations autonomes après provisioning. Les
évaluations non affectées et les sessions retirées ne sont pas collectables.
Les règles pré-provisionnement restent nécessaires au mode autonome. Les
politiques 05.4.2 sont incluses, mais le workflow actif reste déclenché par le
formateur. Aucune modification des résultats publiés, de l'API participant,
de la facturation, ni aucun déclenchement automatique.

Pour un nouvel évaluateur, enregistrer son adaptateur, valider son manifeste,
déclarer son contrat de projection et son plan de données. Réutiliser les
collecteurs et éditeurs lorsque compatibles ; créer un handler explicite
pour une nouvelle forme de notation. Le type hybride reste prévu mais aucun
nouveau moteur hybride n'est implémenté dans ce sprint.
