# Description pédagogique — Sprint 05.4.1

> Complément 05.4.2.1 révision 2 : pour un évaluateur basé sur les livrables,
> les références d'évaluation des activités actives définissent le plan de
> collecte. Les chemins restent ceux du catalogue ou de la surcharge du
> participant ; la sauvegarde d'une activité ne collecte ni ne note. Voir
> [EVALUATOR-WORKSPACE.md](EVALUATOR-WORKSPACE.md).

**Statut :** premier incrément implémenté, recette locale par GHDE Formation à effectuer. Ce complément prévaut sur la description prospective de 05.4.0 pour les activités. Il ne refond pas les autres modules.

## Responsabilités et liens

```
  lab.yaml (identité, services, accès)
       |
  pedagogy.yaml (activités, consignes, livrables) ---- référence ----> evaluation.yaml
       |                                                               (critères/barèmes)
       v                                                                    |
  PedagogyService + révision individuelle                           EvaluationEngine
       |                                                                    ^
       +--> Learning / Activities (formateur)                       preuves / relevés
       +--> Votre parcours pratique (participant)                           |
       +--> dossier pédagogique (HTML/JSON)                       collecte existante
                                                                            |
                                                      résultat / progression / publication
```

Une activité décrit **ce qu'on demande de faire**, non **comment on vérifie** ou **combien de points cela vaut**. Une activité peut être informative, obligatoire pédagogiquement mais non évaluée, ou liée à une ou plusieurs définitions d'évaluation. Plusieurs activités peuvent référencer la même définition. Ces liens sont informatifs et ne déclenchent aucun calcul, aucune collecte, aucun script, aucun changement de configuration de lab, aucun transfert de fichier, aucun changement d'affectation. Ils ne conditionnent pas la publication des résultats existants. Le catalogue d'activités n'a pas d'indicateur d'achèvement ou de date limite dans ce sprint ; la progression existante reste celle des évaluations et indicateurs de suivi.

## Contrats des fichiers

- `lab.yaml` : référence technique de l'identité/version et des services visibles.
- `pedagogy.yaml` : nouveau fichier facultatif par lab, décrivant les activités ; absence = fonctionnalité non disponible pour ce lab, pas d'erreur de session.
- `evaluation.yaml` et définitions d'évaluation supplémentaires : critères, type, barème, sélection et état indépendant de l'activité.
- `learning.yaml` (si présent) : profils techniques existants de collecte, ressources/corrections selon les contrats historiques. Le nouveau YAML ne duplique pas leurs règles.
- Les configurations de provisionnement, fichiers de ressources, corrigés, observations et résultats conservent leurs responsabilités.

Le fichier `labs/<lab-id>/pedagogy.yaml` est contrôlé par le concepteur du lab et validé à la lecture contre `schemas/pedagogy.schema.json`. La version du lab doit être identique à `lab.yaml`. Un identifiant d'évaluation doit exister dans le catalogue du même lab, quelle que soit son affectation. Le chemin d'une application est en réalité son identifiant de service déclaré dans les accès du lab. Un livrable est un chemin attendu, non un fichier ni un test. Aucun champ de code ou de commande n'est autorisé.

| Champ | Fonction |
|---|---|
| schema_version | Version du contrat structurel, égale à 1. |
| lab_id, lab_version | Identité et version exactes du lab. |
| pedagogy_version | Version éditoriale des descriptions, à incrémenter par le concepteur. |
| activities | Liste ordonnée des activités, éventuellement vide. |
| id, enabled | Identifiant stable et unique dans le lab ; visibilité de l'activité. |
| title, description | Intitulé et description textuelle. |
| duration_minutes | Durée estimée indicative (entier positif ou null). |
| objectives, prerequisites, instructions | Listes de textes ; aucune exécution. |
| applications | Identifiants de services existants du lab. |
| resources | Liste de références : title, source (resources ou exchange), path relatif. |
| deliverables | Liste : id unique, title, path relatif à workspace (sous livrable/), required booléen. |
| evaluations | Liste d'identifiants d'évaluation du lab ; [] valide. |

Exemple minimal valide pour APPSEC (sans évaluation) :

```yaml
schema_version: 1
lab_id: GHDE-APPSEC-001
lab_version: 0.1.0-draft
pedagogy_version: 1.0.0
activities:
  - id: SYNTHESE
    enabled: true
    title: Synthèse du parcours
    description: Rédiger une synthèse de la formation.
    duration_minutes: 20
    objectives: [Synthétiser les connaissances]
    prerequisites: []
    instructions: [Déposer une synthèse dans le dossier livrable.]
    applications: [workstation]
    resources: []
    deliverables:
      - id: note
        title: Synthèse
        path: livrable/synthese.pdf
        required: true
    evaluations: []
```

Les références resources sont relatives à /opt/ressources ; exchange à workspace/exchange. Ces fichiers doivent être mis à disposition par les fonctions existantes. Elles ne sont ni des liens web, ni des liens de téléchargement. Le participant retrouve les fichiers dans l'éditeur. Les références de correction ne sont pas acceptées ; aucune lecture du système de fichiers n'est déclenchée par la description. Les textes sont affichés sans interprétation HTML. Schéma strict, taille bornée à 128 KiB, 30 activités, chemins relatifs sans traversée, aucune alias YAML. Les ressources et livrables ne sont pas vérifiés automatiquement. required signifie « attendu », pas « critère évalué ».

## Personnalisation et cycle de vie

Un lab possède des valeurs de catalogue, l'affectation (session) possède éventuellement une révision individuelle. En l'absence de révision personnalisée, les valeurs du YAML sont lues à chaque consultation. La sauvegarde formateur enregistre un instantané indépendant et un SHA-256 du catalogue, avec numéro de révision croissant et date. On peut modifier les champs, réordonner, désactiver/réactiver les activités, changer les références. L'ajout ou la suppression d'un ID d'activité du catalogue est réservé au concepteur ; les livrables d'une activité peuvent en revanche être ajoutés ou retirés par le formateur. Restore catalogue defaults crée une nouvelle révision et rétablit l'héritage. Une activité non notée reste possible.

Une personnalisation n'est pas automatiquement écrasée par une mise à jour du fichier : un écart de hash est signalé au formateur. Si les IDs/références ne sont plus valides, l'activité est indisponible côté participant jusqu'à restauration des valeurs par défaut, afin de ne pas montrer un contrat invalide. Si la version du lab diffère de la session, aucune activité n'est exposée. Le formulaire est protégé par un token de concurrence incluant la révision, le hash du catalogue et le contexte d'affectation des évaluations. Il réutilise le verrou d'édition existant : pas de modification d'une affectation retirée, pendant des opérations de transition, ou en mode autonome hors NEW. Ce verrou ne définit pas les politiques futures d'évaluation automatique.

La table additive `pedagogy_revisions_v1` a pour clé (session_id, revision), avec FK sur sessions, manifest_sha256, activities_json, is_custom et created_at. Maximum 200 révisions par session ; aucune migration destructrice. Elle est indépendante des tables d'évaluations et de progression. Les révisions individuelles n'invalident pas les scores existants en modifiant des textes. Les valeurs héritées précédemment sans sauvegarde individuelle ne constituent pas un historique exhaustif des versions Git du catalogue.

## Interfaces

- Formateur : GET/POST /api/v1/learning/sessions/{session_id}/activities et GET .../activities/history. Le POST respecte la protection des actions du dashboard et renvoie 409 si le contexte a changé. Le formulaire peut être rechargé.
- Participant : GET /participant/s/{session_id}/api/activities, borné à la session authentifiée ; aucun POST. Seulement les activités activées, références aux évaluations effectivement attribuées, aucun historique privé.
- Archives : catégorie activities dans l'export pédagogique ; activities.html lisible, activities.json avec descriptions effectives et snapshots des révisions sauvegardées. Les notes et fichiers restent dans leurs propres sections. Ancien format de backup technique non étendu : conserver une sauvegarde complète du runtime SQLite et fichiers pour la restauration.

## Décisions reportées

Granularité au niveau de chaque objectif/challenge : pas de métadonnées spécifiques à chaque challenge dans ce premier incrément ; les IDs d'activités sont distincts des IDs d'évaluation et le détail des objectifs attribués reste dans le parcours existant. Aucun évaluateur autonome ou de code, aucune politique de finalisation, aucune synchronisation LMS, aucun déclenchement automatique. Les descriptions d'exemple APPSEC et OT sont à personnaliser par GHDE Formation ; celle d'OT ne suppose aucune topologie industrielle opérationnelle.
