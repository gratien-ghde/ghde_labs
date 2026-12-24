# Politique d'évaluation — contrat 05.4.2

**Statut :** configuration et traçabilité implémentées, recette locale à effectuer. L'exécution autonome n'est pas activée. La version HTML consolidée des manuels est prévue avant Moodle.

## 1. Séparation des responsabilités

```
lab.yaml                 identité, services et accès
pedagogy.yaml            travail demandé, activités, consignes et livrables
learning.yaml            preuves et profils de collecte
evaluation.yaml          évaluateur, critères et méthode de calcul
evaluation-policy.yaml   QUI déclenche / valide / publie (intention)
                   |
             EvaluationPolicyService
             révisions par session et évaluateur
                   |
       Dashboard (intentions) + archive pédagogique
                   |
       [activation et contrôle des acteurs : futur sprint]

EvaluationEngine         calcul à partir de preuves, résultat immuable
Publication actuelle     validation et publication explicites du formateur
CompositeProgressEngine  progression des objectifs
CompositeGradeEngine     note calculée sur les publications
```

Une politique ne change pas les objectifs, le barème, la pondération, les critères, les identifiants de preuve ni les résultats. Le type d'évaluateur et la politique sont orthogonaux : un évaluateur déterministe (calcul automatique) peut être piloté entièrement par le formateur. Passer un évaluateur automatique en mode manual signifie que le formateur demande le calcul et contrôle sa publication ; cela ne le transforme pas en grille manuelle. Une grille de reporting exige un jugement humain et ne peut pas être déclarée automatique.

La politique n'est pas une autorisation, ne remplace pas le contrôle d'accès, la validation des résultats ou le mode de session, et ne contient ni commande, ni adresse réseau, ni méthode de test.

## 2. Manifeste facultatif du lab

Chemin : `labs/<lab-id>/evaluation-policy.yaml`. Il complète, **sans modifier** `evaluation.yaml`. Le champ historique `publication.mode: manual` de ce dernier décrit le seul workflow exécuté en 05.4.2 ; on ne le change pas pour préserver les empreintes et la validité historique.

```yaml
schema_version: 1
lab_id: GHDE-APPSEC-001
lab_version: 0.1.0-draft
policy_version: 1.0.0
policies:
  appsec-evaluation:
    mode: manual
    partial_publication: trainer
    final_validation: trainer
    final_publication: trainer
  appsec-report:
    mode: manual
    partial_publication: trainer
    final_validation: trainer
    final_publication: trainer
```

| Champ | Sens |
|---|---|
| schema_version | Version structurelle 1. |
| lab_id, lab_version | Identité/version exacte du lab. |
| policy_version | Version de contenu éditée par le concepteur. |
| policies | Dictionnaire indexé par identifiants d'évaluateurs déclarés dans evaluation.yaml. |
| mode | manual (formateur), automatic (future demande de calcul côté participant). |
| partial_publication | trainer ou automatic (publication provisoire future après contrôle du résultat). |
| final_validation | trainer ou automatic (future validation des conditions de finalisation). |
| final_publication | trainer ou participant_confirmation (future confirmation explicite). |

En 05.4.2, les deux exemples de catalogue sont intégralement manuels. En l'absence de fichier ou d'entrée pour un évaluateur, les valeurs intégrées sont toutes trainer et mode manual. Les références ne créent pas d'évaluateur, d'affectation ni de résultat. Le schéma est strict, limité à 32 KiB et 20 entrées ; clés inconnues, doublons, alias YAML, chemin de manifeste extérieur au lab et référence inconnue sont refusés. Les champs de politique sont tous obligatoires dans une entrée.

Contraintes de cohérence :

- manual ⇒ publication partielle, validation finale et publication finale toutes trainer ;
- automatic ⇒ l'adaptateur installé doit déclarer explicitement sa compatibilité de politique ; Juice Shop est le seul opt-in actuel ;
- participant_confirmation ⇒ final_validation automatic ;
- aucune publication finale immédiate sans confirmation humaine n'est un mode autorisé par ce contrat ;
- manual_rubric ne peut être automatique ; un simple changement YAML ne peut pas créer la capacité.

Une validation automatique future signifie uniquement contrôle de la validité/complétude d'un résultat, pas réussite pédagogique forcée. Un résultat partiel n'est pas un verdict final ; un résultat final peut être inférieur à 100 %.

## 3. Affectation individuelle et versionnement

Comme les autres configurations du lab, les valeurs initiales proviennent du catalogue. Le formateur peut enregistrer une politique par couple session/évaluateur dans Learning → Evaluation → Workflow policy. Le bouton Use catalogue policy rétablit l'héritage et enregistre une nouvelle révision. Les politiques ne modifient pas les critères ni l'affectation des autres évaluateurs. Les évaluateurs non affectés restent consultables mais non modifiables.

La table SQLite additive `evaluation_workflow_policy_revisions_v1` utilise (session_id, evaluation_id, revision) comme clé ; manifest_sha256, evaluator_kind, policy_json, is_custom et created_at assurent l'historique des paramètres individuels enregistrés. 200 révisions maximum par couple. La révision 0 hérite des valeurs de catalogue. Après rétablissement de l'héritage, une future mise à jour du catalogue peut modifier les valeurs héritées ; les snapshots sauvegardés restent les mêmes. Les changements de fichier jamais enregistrés en révision individuelle ne constituent pas un historique des versions Git.

Un override n'est jamais écrasé silencieusement par une mise à jour du fichier. Un écart d'empreinte de catalogue est signalé (`catalogue_changed`), permettant une revue. Si la capacité ou le type de l'évaluateur a changé, l'ancien override est signalé `reset_required` ; le formateur peut restaurer le catalogue. Une session liée à une autre version du lab est en lecture seule. Le token d'édition porte sur session, évaluateur, révision, empreinte du catalogue et contexte d'affectation ; conflit = HTTP 409. Le service réutilise les contrôles d'édition de la sélection : affectation retirée, état de transition, version de lab incompatible ou session autonome après NEW verrouillent les écritures.

Pour éviter une ambiguïté, l'API retourne séparément :
- `configured_policy` : intention enregistrée/héritée ;
- `catalogue_policy` : valeurs initiales courantes ;
- `active_workflow` : workflow existant, toujours manuel pour ce sprint ;
- `supports_automatic` : capacité déclarative de l'adaptateur ;
- `self_service_enabled: false` : aucune activation participant.

## 4. Interfaces et export

Toutes les routes sont privées côté formateur, avec protection same-origin existante pour les écritures :
- GET /api/v1/evaluation/sessions/{session_id}/policies/{evaluation_id}
- POST au même chemin, corps exact expected_token + policy (null = rétablir le catalogue).
- GET .../history : révisions individuelles sauvegardées.

Le portail participant n'a pas de route de modification ni de lancement liée à cette politique. Le calcul, les validations, les demandes de réévaluation, les publications et la progression actuels ne sont pas modifiés. Le formateur peut toujours traiter les évaluations comme auparavant, même si un mode automatique est configuré pour le futur.

Dans le dossier pédagogique, lorsque la catégorie Evaluations est sélectionnée : evaluations/workflow-policies.json et section lisible dans evaluations/history.html. Les politiques sont un instantané courant et des révisions de configuration ; elles ne sont pas présentées comme le contexte immuable des anciens résultats. Un manifeste invalide est signalé indisponible dans cet export sans empêcher l'export des notes historiques. Le backup technique précédent n'a pas été étendu : sauvegarder le runtime SQLite et ses fichiers complets.

## 5. Conditions de la future activation

Le sprint 05.4.3 devra définir et vérifier le contrôle d'accès participant, les états autorisés, le gel des politiques au démarrage des sessions autonomes, les limites et la concurrence des demandes, la séparation des états provisoire/final et la confirmation finale explicite. Le futur workflow de notation doit se limiter aux preuves autorisées de la session et ne doit pas transformer une politique de notation en déclenchement de tests de sécurité. Les décisions pédagogiques manuelles demeurent manuelles. Aucune route de demande d'évaluation automatique, aucun ordonnanceur ni changement des collecteurs n'est livré en 05.4.2. Pas de Moodle pour l'instant.
