# Sprint 05.4.2.13 — Affectation, difficultés et barème Coding Challenges

## État
Le sprint 05.4.2.12 a été exécuté sur les deux sessions Docker Desktop de gp1.
Les deux détections de 35 Coding Challenges (dont un désactivé), la capture
et l'export individuel ont réussi. Le code intermédiaire 1 et la correspondance
des états avec le Score Board n'ont pas encore été attestés. La note réelle
reste interdite.

## Contrat de l'évaluateur
- Type enregistré : `juice_shop_coding`, instance optionnelle `appsec-coding`.
  Aucun changement des évaluateurs classiques ou Reporting, aucun nouveau
  default_evaluation_id. Pas d'activation automatique.
- Configuration enregistrée avec la révision du moteur générique, via
  `configure_session` et jeton de concurrence. La liste de challenges et les
  deux difficultés indépendantes sont dans le même snapshot de règle.
  Une configuration vide représente l'absence d'objectifs, jamais « tous ».
- Pour chaque challenge, `find_it_difficulty` et `fix_it_difficulty` sont des
  entiers 1–6, choisis par le formateur ; la difficulté classique n'est pas
  recopiée. Aucune configuration implicite depuis un progrès participant.
- Les deux poids entiers strictement positifs totalisent 100 ; 40/60 par
  défaut. Seuil de réussite indépendant (70 % par défaut, modifiable).
- La sélection d'évaluateurs reste celle du moteur générique. Le collecteur
  est le même que le sprint 12, mais la tentative interne d'évaluation
  possède un exercice distinct, son identifiant d'évaluateur et le SHA-256
  de la configuration effective. La collecte ne contient que les clés
  explicitement affectées ; les diagnostics 05.4.2.12 restent indépendants.
- Le résultat JSON conserve le contrat d'observation, notamment
  `assessment_available: false`. Celui-ci n'est pas un bouton d'autorisation.
  L'accès à l'observation historique reste en lecture seule, avec vérification
  d'identité et d'intégrité. Un échec récent ne devient pas une ancienne réussite.
- Aucun header, réglage client, option CLI, politique ou donnée importée
  n'autorise une note : le registre déclare explicitement le verrou pour cette
  version. Le moteur refuse le calcul réel avant collecte, l'adaptateur refuse
  aussi le calcul réel, l'import de résultats de cet évaluateur est refusé.
  En mode autonome, activation et collecte sont refusées.
- L'évaluateur de prévisualisation n'entre ni dans la progression composite
  ni dans la note composite ; leurs jetons et poids historiques sont préservés.
  Il n'apparaît pas comme évaluation participante active ou exportable.
  La configuration reste testable en CLI formateur ; le bouton de configuration
  de l'ancienne interface est volontairement désactivé pour ce type, jusqu'au
  sprint 05.4.2.14. Pas de nouveau template HTML ni code JS.

## Formule de référence (calcul pur, testé sur données synthétiques)
Pour chaque étape, la difficulté est son poids relatif dans l'étape.
Sur les seuls objectifs non désactivés :
- Find It : F = somme des difficultés Find It réussies / somme des difficultés Find It affectées.
- Fix It : X = somme des difficultés Fix It réussies / somme des difficultés Fix It affectées.
- Score en pourcentage = 40 × F + 60 × X (ou autres poids configurés).
- Le résultat est normalisé sur 100. Les critères sont normalisés par étape
  sur le même total. Le moteur commun arrondit le pourcentage à deux décimales.

Exemple : deux Coding Challenges A (Find 1, Fix 6) et B (Find 3, Fix 2).
A réussi aux deux étapes et B réussi à Find It seulement :
F = 4/4, X = 6/8, résultat = 85/100. La pondération 40/60 est exacte même
si les sommes des difficultés sont différentes.

| État | Traitement de référence |
|---|---|
| solved | attribution des points |
| unsolved | zéro, conservé au dénominateur |
| blocked | zéro, conservé au dénominateur |
| disabled | exclusion des deux étapes |
| missing / unknown | état incomplet, aucun résultat numérique |
| aucun objectif éligible | état incomplet, aucune note |
| aucun objectif affecté | not_assigned |

Le calcul pur valide aussi le périmètre, l'unicité, les compteurs et la
cohérence des deux étapes (pas de Fix It réussi sans Find It réussi).
Il est testé par des données synthétiques et n'est pas présenté comme
une note réelle ni exposé par une commande d'évaluation.

## Recette réelle et suite
Voir INSTALL-SPRINT-05.4.2.13.md. Comparer les observations normalisées aux
indicateurs déjà visibles dans le Score Board, sans modifier les états.
Le cas code 1 encore non observé doit rester non confirmé si absent.
Une future livraison pourra intégrer le mapping vérifié au calcul en production.
05.4.2.14 : éditeur FR/EN, vue de progression et observations détaillées,
portail participant et publication seulement après validation de la source.
