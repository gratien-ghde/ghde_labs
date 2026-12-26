# Sprint 05.4.2.13.4 — Validation fonctionnelle Juice Shop Coding Challenges

## Objectif et limite de validation

Cette étape prépare et formalise la recette du mapping pour Juice Shop 20.2.0. Une archive du projet et des tests simulés ne prouvent pas à eux seuls la signification des valeurs `codingChallengeStatus` dans l'interface réelle. La validation définitive exige une comparaison, sur le conteneur effectivement utilisé, entre l'état brut exposé par `/api/Challenges` et l'affichage correspondant dans le Score Board / l'interface Coding Challenge.

En conséquence, le sprint conserve volontairement :

- `assessment_available: false` ;
- `trust: unverified_runtime` ;
- `stage_status_source: unverified` (ou la valeur diagnostique historique, jamais une preuve de validation) ;
- `classic_prerequisite_configuration: unverified` ;
- le verrou d'évaluation de `JuiceShopCodingEvaluator`.

Aucun statut n'est promu en `solved`, `unsolved` ou `blocked` sur la seule base d'une supposition. Aucun score officiel n'est calculé.

## Protocole de recette sur le conteneur réel

1. Démarrer une session APPSEC de test avec Juice Shop 20.2.0 et noter son identifiant de conteneur et son image digest.
2. Exécuter `python -m ghde_labs learning coding-discover <SESSION_ID>` et conserver le JSON intégral comme preuve brute, sans modifier les champs.
3. Dans l'interface du même conteneur, ouvrir les Coding Challenges. Pour plusieurs challenges représentatifs, relever séparément l'état affiché de Find It et Fix It, ainsi que l'état classique/prérequis lorsqu'il est visible.
4. Pour chaque observation, associer l'identifiant stable du challenge, `codingChallengeStatus`, disponibilité, état Find It observé, état Fix It observé, état classique et capture/horodatage de la preuve.
5. Répéter au minimum pour : challenge non commencé, Find It terminé seulement, Find It et Fix It terminés, challenge désactivé, challenge classique non terminé, et challenge absent/non applicable.
6. Ne conclure à un mapping de version que si chaque valeur brute est observée dans un état UI reproductible. Si plusieurs états UI correspondent à la même valeur brute, le mapping doit inclure les autres champs nécessaires ou rester non déterministe et bloqué.
7. Après validation, faire réviser la matrice et les preuves avant toute modification du mapping ou déverrouillage de l'évaluation.

## Matrice de preuves à compléter

Le fichier `juice-shop-20.2.0-validation-template.json` fournit un modèle. Il ne contient volontairement aucune correspondance présumée.

| Cas | Valeur brute | UI Find It | UI Fix It | État classique | Preuve | Conclusion |
|---|---:|---|---|---|---|---|
| Non commencé | À relever | À relever | À relever | À relever | Capture + horodatage | En attente |
| Find It terminé | À relever | À relever | À relever | À relever | Capture + horodatage | En attente |
| Find It + Fix It terminés | À relever | À relever | À relever | À relever | Capture + horodatage | En attente |
| Désactivé | À relever | À relever | À relever | À relever | Capture + horodatage | En attente |
| Prérequis classique non satisfait | À relever | À relever | À relever | À relever | Capture + horodatage | En attente |
| Absent / non applicable | À relever | À relever | À relever | À relever | Capture + horodatage | En attente |

## Règles de sécurité conservées

- `disabled` est exclu du dénominateur uniquement si les deux étapes sont explicitement désactivées.
- `missing` et `unknown` bloquent l'évaluation.
- `Fix It = solved` sans `Find It = solved` est incohérent et rejeté.
- Un prérequis classique non vérifié ne peut pas être traité comme satisfait.
- Les pondérations 40/60 et les difficultés par défaut 3/6 et 4/6 sont des paramètres pédagogiques, pas des preuves de validité du mapping.
- La sélection des 34 challenges reste une affectation du formateur et ne prouve pas que leur état de réalisation est correctement interprété.

## Critère de sortie du sprint

Le sprint n'est fonctionnellement clôturé que lorsque la matrice est renseignée à partir de preuves réelles, revue, et qu'un test d'intégration confirme la même interprétation sur le runtime 20.2.0. Jusque-là, l'état du sprint est **recette préparée — validation runtime en attente**, et la notation reste verrouillée.
