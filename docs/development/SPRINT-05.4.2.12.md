# 05.4.2.12 — Collecteur et observations des Coding Challenges

## Contrat et responsabilités

- Le sprint 05.4.2.11.1 a été confirmé sur deux sessions réelles du groupe gp1 :
  116 challenges classiques, 35 Coding Challenges, 34 listés, un désactivé
  pour Docker, 35 codes lisibles. Codes observés : 0 et 2 (pas 1).
- La découverte reste purement diagnostique et ne crée aucun historique.
- Le module `learning/coding_observation.py` normalise les métadonnées, sans
  consulter de solution ni évaluer. Transport : adaptateur Docker existant,
  deux lectures fixes de métadonnées, vérification des identités de session
  et de conteneur, port loopback, limites et verrou de cycle de vie existants.
- Le service `application/coding_observations.py` orchestre la sélection,
  la collection et l'historique, sans interface web. Les tentatives techniques
  non notées réutilisent les tables SQLite existantes, les événements
  `collection.result` et le stockage de fichiers avec SHA-256.
- Les tentatives sont distinctes des exercices pédagogiques et de la
  collecte classique. Aucun catalogue global, aucun fallback vers une
  instance de référence, aucun accès au runtime en lecture d'historique.
- Une opération collective sélectionne explicitement 1 à 100 sessions
  du même groupe, lab, version ; toutes doivent être RUNNING, non retirées
  et Docker APPSEC. Prévalidation avant collecte. Une erreur runtime
  n'empêche pas la collecte des autres et est historisée par participant.
- Par défaut, capture du catalogue Coding complet. Les filtres facultatifs
  `--key` ne constituent jamais des affectations pédagogiques.
- La dernière tentative en échec reste visible ; on ne lui substitue
  pas une réussite antérieure. Les anciennes observations restent consultables
  par leur ID. Une nouvelle collecte crée une nouvelle tentative.
  L'export vérifie le SHA-256, n'écrase pas un fichier existant et n'exporte
  que le JSON normalisé du participant sélectionné.
- Aucun accès supplémentaire dans le portail ni dans le mode commercial.
  Aucun enregistrement dans le registre des évaluateurs, aucun résultat,
  score, publication, politique ou nouvelle colonne SQL.

## États provisoires de référence

L'indicateur `codingChallengeStatus` est un entier, et non le booléen
`solved` du challenge classique. La documentation Score Board décrit
les deux étapes indépendantes de la réussite classique. Les compteurs
de métriques publiés en amont distinguent les codes 0, 1 et 2.
Pour la version **20.2.0 uniquement**, le collecteur présente cette
interprétation de référence, en attente de confirmation visuelle sur
l'instance effectivement déployée :

| Code brut | Find It | Fix It |
| --- | --- | --- |
| 0 | unsolved | blocked (prérequis Find It selon le modèle de référence) |
| 1 | solved | unsolved |
| 2 | solved | solved |
| autre / non lisible | unknown | unknown |

Le code 1 est couvert par des fixtures synthétiques, pas encore observé
dans les relevés réels. Une version différente reste non mappée. Les
métadonnées de disponibilité ne sont pas assimilées à l'échec :
`disabled`, `missing`, `unknown` sont propagés aux deux étapes.
Le statut du challenge classique et son prérequis par défaut sont
enregistrés séparément ; la configuration effective de ce prérequis
et l'activation globale des Coding Challenges restent inconnues.
Le catalogue est filtré (aucune description, aucun indice, aucun code
source ni solution). La difficulté classique est informative ; les
difficultés GHDE des deux étapes restent nulles.
La capture porte explicitement `trust: unverified_runtime`,
`assessment_available: false` et
`stage_status_source: upstream_reference_mapping_pending_ui_validation`.
Elle n'est pas utilisable pour noter en l'état.

## Recette réelle avant 05.4.2.13

Collecter les sessions p1 et p2 déjà démarrées. Vérifier que les identités,
comptes, états et dates sont indépendants, comparer uniquement les
indicateurs du Score Board qui sont déjà présents dans les instances
et les observations (aucune manipulation d'état). Si possible confirmer
les trois codes, sinon noter les codes non observés. Vérifier que les
collectes successives enrichissent l'historique et que les exports
correspondent à chacun des participants. Le code 1 ne doit pas être
déclaré confirmé faute de cas réel. Le sprint 05.4.2.13 intégrera la
difficulté GHDE 1–6 par étape, la pondération 40/60, le barème et les
conditions de notation après cette validation.
