# Sprint 05.4.2.11.1 — Socle de découverte corrigé (compatibilité Juice Shop 20.2.0)

## Décision d'architecture

Le futur évaluateur **GHDE Juice Shop Coding Challenges** sera indépendant de
`juice_shop` (challenges classiques) et de `manual_rubric` (Reporting).
Il utilisera le contrat commun des évaluateurs, sans modifier les affectations,
barèmes, observations ou notes des instances existantes. Identifiant de type
réservé pour la conception : `juice_shop_coding`. Il n'est pas encore enregistré
dans le registre des évaluateurs : un évaluateur incomplet ne doit pas être
proposé au formateur ou au participant.

L'OWASP Juice Shop dispose d'une liste de clés avec Coding Challenge et d'un
suivi Find It / Fix It distinct du pourcentage des challenges classiques.
L'accès est conditionné par défaut à la résolution du challenge classique
associé. Ce comportement peut dépendre de la configuration et de la version.
Le catalogue de clés ne suffit donc pas à attester que les deux étapes sont
activées et collectables dans l'instance réelle.

Sources amont : [Challenge tracking](https://help.owasp-juice.shop/part1/challenges.html)
et [Customization](https://help.owasp-juice.shop/part1/customization.html).

## Diagnostic réel et décision technique

Le relevé HTTP fourni par le formateur sur p1 établit que Juice Shop 20.2.0
renvoie bien la version et le catalogue classique en JSON, mais que la route
initialement supposée renvoie une page HTML. Le catalogue JSON existant expose
les champs booléen `hasCodingChallenge` et numérique `codingChallengeStatus`.
La découverte utilise le premier ; le second est conservé comme code opaque
à confronter aux états affichés par l’application. Aucun accès au code source
ni exécution dans le conteneur n’est nécessaire.

Validation réalisée sur le JSON complet fourni : 116 entrées classiques,
35 Coding Challenges associés, dont 34 listés et 1 signalé désactivé dans Docker.
Les 35 codes d’état sont lisibles (34 valeurs 0 et une valeur 2). Cela valide
le format de découverte, pas la sémantique des codes ni le transport du
correctif sur la machine Windows. Le contenu brut n’est pas inclus dans le patch.

| Compatibilité | État | Comportement |
|---|---|---|
| 20.2.0 | Format réel validé sur le relevé fourni | Lecture des métadonnées explicites ; recette locale à faire |
| Autres versions avec le même schéma | Compatibilité structurelle uniquement | Diagnostic possible, pas de certification de notation |
| Drapeau manquant/invalide ou réponse incompatible | Non prise en charge | Échec explicite, pas de catalogue vide artificiel |


## Périmètre livré

- Commande locale explicite `python -m ghde_labs learning coding-discover SESSION_ID`.
- Identification de l'instance réelle : session/lab, identifiant du conteneur,
  identifiant immuable de l'image Docker en cours d'utilisation, version
  applicative déclarée. Aucune déduction depuis le tag mutable `latest`.
- Découverte dynamique des clés des Coding Challenges et rapprochement exact
  avec les métadonnées du catalogue classique. Aucun catalogue statique codé
  en dur, aucun recours à un catalogue de démonstration.
- Projection indépendante, sans les états de réussite classiques ni les
  détails des exercices. Code d’état Coding Challenge brut, sans interprétation. La difficulté classique est conservée uniquement
  à titre informatif ; les deux difficultés GHDE ne sont pas encore définies.
- Diagnostic des formats incompatibles : échec explicite si version ou
  réponses non valides, clés dupliquées, incohérence avec le catalogue
  classique, identité du runtime modifiée, service ou conteneur indisponible.
  Un catalogue correctement lu mais vide est distingué d'un échec.
- Aucun stockage pédagogique : ni observation, ni score, ni configuration,
  ni affectation, ni nouvel événement. Seul le rapport JSON est retourné
  à l'opérateur local. Il n'existe pas de route Dashboard / participant
  supplémentaire.

## Séparation des responsabilités

| Couche | Responsabilité |
|---|---|
| CLI (`cli.py`) | Point d'entrée local, sélection par ID de session, restitution JSON |
| Application (`application/coding_discovery.py`) | Contrôle de la session APPSEC active, verrou de cycle de vie, orchestration et identité |
| Domaine (`learning/juice_shop_coding.py`) | Contrat de découverte, normalisation, validation, correspondance par clé ; pas de Docker |
| Infrastructure (`infrastructure/adapters/learning_runtime.py`) | Transport existant vers l'instance détenue par la session ; uniquement métadonnées, identité stable |

Le transport de lecture classique est réutilisé plutôt que dupliqué.
La sélection du conteneur, la configuration déclarée et le port loopback
restent vérifiés par l'adaptateur existant. Aucune URL, commande, adresse,
port ou route libre ne peut être passée à cette commande. Les deux
lectures GET sont fixes, avec délais, limite de 1 Mio par réponse, refus
des redirections, proxy d'environnement désactivé et contrôle de l'identité.
Les réponses brutes sont lues dans des répertoires temporaires privés et
supprimées ; le résultat ne contient que les champs normalisés. L'accès
aux solutions, au code source, aux choix et aux extraits de code est hors
périmètre. L'opération n'exécute rien dans le conteneur et n'accède pas à
sa base de données.

## Contrat de découverte v2

- `provider: juice-shop-coding`, `schema_version: 2`. Le rapport est un
  diagnostic local sans persistance ; aucune migration.
- `catalogue_source: challenge_metadata_hasCodingChallenge`.
- `compatibility: observed_schema_20_2_0 | structural_only`.
- `catalogue_status: catalogue_readable | empty_catalogue` : correspondance
  des métadonnées validée, pas certification de compatibilité de la notation.
- `application_version`, `image_id`, `container_id`, `session_id`,
  `lab_id`, `lab_version`, `observed_at`.
- `summary` : nombre de challenges classiques, nombre de Coding Challenges,
  et indicateurs de disponibilité `listed`, `disabled`, `unknown`,
  ainsi que `raw_status_readable` et `raw_status_unknown`.
- `items[]` : clé stable `id`, titre, catégorie, clé et difficulté du
  challenge classique ; disponibilité et deux étapes `find_it` et
  `fix_it`, chacune avec difficulté GHDE non configurée (`null`).
- `raw_coding_status` : entier brut non négatif borné (ou `null` si non
  lisible), sans conversion en réussite ou note. Aucun zéro n’est substitué
  en cas de champ absent/invalide. Les codes inconnus restent opaques.
- `listed` signifie seulement « présent dans le catalogue de clés ».
  `disabled` et `unknown` reflètent les métadonnées de disponibilité du
  challenge classique dans Docker. Aucun de ces états n'est une observation
  de la réussite d'une étape.
- `coding_enabled: unknown`, `stage_status_source: unverified`,
  `assessment_available: false` : garde-fous explicites du sprint.
  Une version qui renvoie les structures attendues n'est pas pour autant
  certifiée compatible. Le rapport ne détermine pas l'activation effective
  des Coding Challenges, l'existence de toutes les corrections, ni la
  source de vérité des états Find It/Fix It.
- `trust: unverified_runtime` : données runtime non attestées, pas de
  preuve sommative.

## Décisions de notation conservées pour le sprint 05.4.2.13

Difficulté GHDE de 1 à 6 configurable par le formateur séparément pour
Find It et Fix It (aucun report automatique de la difficulté du challenge
classique). Pondération initiale choisie : **40 % Find It / 60 % Fix It**.
Le barème, les exclusions, les prérequis et la politique d'évaluation seront
versionnés au niveau de l'évaluation/participant. Il faudra éviter qu'un
prérequis non rempli puisse artificiellement améliorer une note en faisant
disparaître un objectif obligatoire du dénominateur. Une preuve inconnue
ou manquante n'est ni un zéro implicite ni une réussite. Les règles de
finalisation sont à valider avant l'activation de l'évaluateur.

## Recette sur l'installation réelle

La version installée reste à vérifier sur Windows/Docker Desktop. Lancer
la commande sur deux sessions APPSEC démarrées. Vérifier :

1. version applicative et image_id réels ; conteneur_id distinct de l'autre session ;
2. présence de clés uniques et nombre de Coding Challenges cohérent avec
   les boutons visibles dans le Score Board de la version installée ;
3. présence des codes bruts sans interprétation ni données de solution ; aucune modification des
   configurations, notes, demandes ou historique déjà enregistrés ;
4. absence d'appel vers une autre session, d'accès hors loopback ou de
   changement Docker ; session arrêtée/retirée ou données incompatibles
   signalées sans faux catalogue vide.

Le JSON de découverte, notamment version applicative, nombre de clés et
image_id, est le point d'entrée de la validation de compatibilité du
sprint 05.4.2.12. Aucun changement au mode autonome/commercial ni à ses
politiques. La source d'observation distincte Find It / Fix It devra être
vérifiée sur la version effectivement déployée avant de permettre une note.

### Validation fonctionnelle des codes d'état, avant notation

Sur une session de test autorisée, comparer le rapport de découverte avec
le Score Board dans son état actuel : aucun stade accompli, Find It seul
(si déjà accompli), les deux stades accomplis (si déjà accomplis).
Relever uniquement le code brut et le statut visible, sans solutions ni
manipulation des données. Ne pas lancer ni automatiser d'action de résolution,
et ne pas forcer d'état. Vérifier aussi que les états déjà présents de p2
restent indépendants. Si un état intermédiaire n'est pas disponible sur
les données de test, le signaler comme non vérifié. Le passage au sprint
de collecte n'implique pas l'activation d'une notation automatique.
