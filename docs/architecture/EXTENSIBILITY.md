# Architecture pédagogique et extensibilité

## 1. Contrat de base

Le catalogue runtime (lab.yaml et Compose) est indépendant du catalogue learning (learning.yaml). Le lab est versionné. Un exercice possède un ID, un titre, éventuellement description/max_score et des collecteurs. L'affectation individuelle choisit les objectifs APPSEC, et sa révision détermine la définition effective. Une variante pédagogique ne nécessite pas une reconstruction Docker.

![Flux pédagogique](../diagrams/learning.png)

## 2. Collecte et historique

LearningEngine fige la définition et son empreinte canonique à la création d'une tentative. CollectionEngine demande les preuves à DockerCollectorRuntime puis enregistre des artefacts et événements collection.result. Les preuves sont des observations du runtime non vérifiées pédagogiquement ; elles ne certifient pas la réussite. Un artefact est sauvegardé séparément sur l'hôte, avec empreinte et métadonnées.

| Collecteur | Usage | Limites |
|---|---|---|
| file, directory | Récupération du chemin POSIX défini | RUNNING ou STOPPED provisionné ; pas de chemin arbitraire depuis UI |
| command, test | Sortie d'une commande prédéfinie dans le service | RUNNING, argv et utilisateur numérique non root ; pas un évaluateur sécurisé |
| api | GET sur endpoint déclaré du lab | RUNNING, HTTP path limité, pas d'URL arbitraire |
| manual, event | Preuves ou événement fournis par opérateur | Pas de collecte automatique |
| progress | Observation normalisée Juice Shop | RUNNING, catalogue et sélection ; aucune note |

Collecte en lot : une nouvelle tentative par participant sélectionné, résultat collected/partial/failed. Une erreur de collecte n'est pas une note nulle. L'export standard workspace utilise l'exercice réservé GHDE-SYSTEM-WORKSPACE-SNAPSHOT et captures workspace + ressources, indépendamment des exercices déclarés. La limite du store est de 100 Mio et 10 000 entrées par artefact ; les exports groupés ont leurs propres limites.

## 3. Affectations APPSEC

Le registre SCHEMAS de assignments.py comporte actuellement le seul adaptateur APPSEC. Par défaut : tous les objectifs Juice Shop/WebGoat ; modes all, selected, none. L'opérateur peut modifier la sélection en mode instructor_led, même après démarrage (hors états interdits), et le changement enregistre une révision. Mode autonomous : sélection Juice Shop explicite obligatoire, configuration verrouillée lorsque la session n'est plus NEW. Il ne s'agit pas d'une intégration commerciale automatique.

Le catalogue Juice Shop est découvert à partir d'une image locale ou d'une session de référence RUNNING, enregistré par provider avec date et source. Sans catalogue réel, la liste initiale est un exemple, pas l'inventaire de l'image. Le choix des objectifs est pédagogique ; il ne supprime pas les challenges de l'application elle-même.

APPSEC-JUICE-ASSIGNED applique la configuration effective. La dernière observation est filtrée par exercice et définition ; une configuration modifiée peut rendre le résultat definition_changed (collecter à nouveau). Solved/available et exceptions (missing, disabled, unknown) sont séparés. Les exceptions ne sont pas des échecs. Les données détaillées et JSON sont exportables. Le portail participant ne lit que les champs normalisés de sa propre session. En RUNNING, il peut actualiser son suivi sans intervention du formateur, via le même adaptateur runtime mais sans CollectionEngine.collect, tentative ni artefact. La lecture directe n'est pas une preuve d'évaluation ; les observations persistées du formateur et leur historique sont inchangés.

WebGoat/WebWolf restent accessibles pour la pratique, mais la collecte WebGoat est retirée depuis 05.3.4.2 (manifeste et historique anciens conservés, exercices retirés de la vue active). Aucun mot de passe participant n'est requis pour Juice Shop. Il n'existe pas de progression WebWolf.

## 4. Publication et résultat

Le formateur envoie des documents à workspace/exchange, publie explicitement les corrections depuis le dossier hôte correction et consulte l'historique. Ces opérations ne sont pas la soumission officielle de travaux. L'éditeur permet au participant de manipuler ses fichiers ; aucune remise formelle horodatée à l'initiative du participant n'est livrée.

Il existe une primitive d'assessment CLI : learning assessment-add enregistre toujours le score manuel historique d’une tentative. Le nouveau moteur est distinct de cette primitive. Il charge le manifeste evaluation.yaml, choisit un adaptateur enregistré, résout règles catalogue/participant et fige le contexte (version du lab, du manifeste et d’adaptateur, affectation et définition de collecte). Le premier adaptateur utilise la collecte officielle Juice Shop : une nouvelle tentative, preuve persistée, normalisée et vérifiée par hash.

Le contrat de résultat expose status, earned_points, max_points, score_percent (0 à 100, arrondi à deux décimales), passed si un seuil est défini, critères et message. Au choix : un point par challenge, pondération difficulté 1 à 6, ou poids personnalisés positifs entiers. Seuls les objectifs affectés comptent ; en mode all, les objectifs désactivés dans Docker sont explicitement exclus. En mode selected, tout objectif manquant/désactivé/inconnu rend la note indéterminée. Une erreur de collecte n'est jamais un zéro.

Les règles sont héritées du YAML, puis éventuellement surchargées par le formateur au niveau catalogue puis par affectation. Le YAML n'est pas réécrit. Un parcours accompagné peut évoluer ; pour le mode autonome, une règle individuelle explicite enregistrée avant provisionnement est requise et verrouillée après NEW. Une modification de règle ou d'affectation impose une nouvelle évaluation avant validation/publication. Un changement de preuve ou de conteneur observé invalide le brouillon. Une note déjà publiée reste historique.

États distincts : résultat draft, validated (feedback facultatif), published. Le formateur déclenche le calcul sur un ou plusieurs participants, valide et publie individuellement. Le portail ne reçoit que la dernière version publiée de sa propre session. Une note ne certifie pas l'intégrité de l'application volontairement vulnérable ; elle reflète une observation normalisée du runtime, dans un environnement de formation maîtrisé.

### Grille manuelle (05.3.5.4)

Le registre sélectionne `manual_rubric` pour une définition déclarative indépendante du collecteur. Le formateur saisit les points et commentaires de chaque critère. Le moteur valide les valeurs, distingue null de zéro, calcule le pourcentage côté serveur et fige le barème et la saisie dans chaque révision. Les identifiants d'artefacts sont facultatifs, exclusivement rattachés à la session notée ; les métadonnées et empreintes des contenus sont conservées et revérifiées à la validation/publication. Un changement de grille ou un brouillon plus récent rend l'ancienne version non publiable. Une nouvelle collecte ne rend pas obsolète une preuve manuelle explicitement choisie.

Le moteur réutilise les tables de résultats, de règles et de transitions ; aucune migration destructive. La notation des sessions arrêtées ou détruites est possible sans Docker, si l'affectation reste active. Les archives restaurent les résultats historiques et les blobs référencés. Les règles modifiables restent dans SQLite ou dans le YAML ; un export/import JSON séparé permet de réutiliser les grilles entre labs compatibles.

### Instances multiples (05.3.5.5)

`EvaluationCatalog.definitions` normalise les manifestes V1 et V2 en instances indépendantes. Le hash de chaque instance est calculé sur sa projection canonique V1 : l'ajout d'un autre évaluateur ne modifie pas les règles existantes. La sélection individuelle est conservée dans `evaluation_selection_revisions_v1` avec une révision par instance ; les changements n'invalident que les brouillons de l'instance affectée. Une sélection explicite ne reçoit pas automatiquement de nouvelles instances. Une instance non affectée ne peut être évaluée ni publiée. Les résultats publiés restent historiques. Les versions et références de preuves sont cloisonnées par session et identifiant d'évaluation.

Le portail renvoie `published_evaluations` (dernier résultat publié de chaque instance) et conserve le champ historique `published` pour la compatibilité. Les résultats ne sont pas agrégés ; l'export vers un LMS n'est pas implémenté.

## 5. Prochains travaux (prévision, pas implémenté)

- Évaluateurs automatiques de code, fichiers et configurations : retirés de la feuille de route immédiate.
- 05.3.5.6 : évaluateur composite.
- 05.4/05.5 : bilans, exports, publication avancée, soumission des livrables.
- 06 : scénario et évaluateurs spécifiques IT/OT à concevoir selon le contenu pédagogique.
- 08 : connecteur Moodle optionnel, synchronisation d'une note pratique publiée.

Une évaluation reste distincte de la preuve et du calcul global LMS. Ne pas permettre la saisie de scripts arbitraires dans le dashboard. Moodle pourra prendre en charge les QCM/H5P et consolider la note globale, sans devenir une dépendance du présentiel. Le contrat interne n'est pas encore un connecteur Moodle/LTI.

Sources : `learning/manifest.py`, `learning/engine.py`, `learning/collectors.py`, `learning/assignments.py`, `learning/appsec.py`, `application/progress_management.py`, `application/participant_progress.py`, `integrations/contracts.py`.


### Dossier pédagogique hors ligne (05.3.5.6)

`application/pedagogical_archive.py` orchestre les catégories sélectionnées après validation du périmètre et sous le verrou local de cycle de vie. Il réutilise la résolution de la dernière capture complète et la vérification des blobs, ainsi que l’inventaire des corrections privées du lab. Les résultats d’évaluation sont lus sans pagination dans une vue SQLite cohérente grâce à `evaluation_history_data`, sans recalcul ni accès aux conteneurs. `application/pedagogical_report.py` transforme ces données en HTML autonome et CSV, en échappant les textes et en neutralisant les cellules de formule.

La sortie est un ZIP de consultation, pas le format d’import V1. Les chemins sont portables ; aucune extraction de fichiers collectés sur l’hôte et aucune exécution. L’export est plafonné à 512 Mio de données non compressées et 100 000 entrées, avec plafond de 32 Mio par rapport/métadonnées. En cas d’échec, aucun ZIP partiel n’est retourné. Le contrat d’évaluation et la future intégration Moodle restent découplés du service de rapport.

## Progression composite (05.3.5.7)

Le composant d'application `CompositeProgressEngine` utilise le registre de stratégies de progression, indépendant des stratégies de notation. Les adaptateurs produisent un nombre réalisé, un total, un état et un horodatage ; la composition calcule une moyenne pondérée des fractions non arrondies. Aucun score n'entre dans le calcul. Les futures évaluations pourront fournir leur propre stratégie sans modifier le calcul transversal. Les stratégies non prises en charge retournent un état indisponible, jamais un zéro inventé.

La vue formateur et l'export utilisent les observations vérifiées enregistrées ; le portail peut réutiliser la lecture directe autorisée existante, sous les mêmes restrictions et sans créer de tentative ni d'artefact. Les résultats manuels sont projetés en simples comptes, sans points, commentaires, ni identifiants de preuve. Le service s'assure que le contexte reste le même après la lecture. Le futur connecteur Moodle pourra consommer le contrat de note publié séparément ; un taux d'avancement ne doit pas être transmis comme note.

Les poids de progression sont des révisions dans `progression_weight_revisions_v1`, liées à la session et à l'empreinte de sélection des évaluateurs. Une nouvelle sélection invalide la pondération précédente ; une nouvelle sauvegarde utilise une vérification optimiste du token. Les poids sont conservés dans la base et la progression instantanée dans l'archive pédagogique, sans modification du format technique V1 de restauration.

## Publication intermédiaire (05.3.5.7.3)

Les calculs manuels immuables conservent les statuts historiques `incomplete` et `complete` : un résultat incomplet ne dispose jamais de `score_percent`, `earned_points`, `max_points` ou `passed` définitifs. La projection indépendante `provisional` (somme des points acquis sur les critères évalués, divisée par la somme des maxima de tous les critères de la grille enregistrée) fournit un pourcentage et des points intermédiaires. Le champ `publication_kind` distingue `partial` et `final` sur les publications. L'API `publish-partial` exige une confirmation explicite, un brouillon actuel, au moins un critère évalué et un en attente, une preuve vérifiée et une affectation valide ; elle enregistre la validation intermédiaire et la publication dans une seule transaction. Les actions finales existantes refusent un résultat incomplet.

La reprise d'une publication partielle actuelle crée une nouvelle révision à la sauvegarde. La grille affectée reste l'unique source de vérité, sans exclusion au niveau de la saisie manuelle. Le retrait d'un critère passe par une révision de la configuration du participant et déclenche un nouveau contexte ; les résultats historiques demeurent immuables. Depuis 05.3.5.7.3, la projection des anciens résultats provisoires utilise également le barème complet de leur grille enregistrée, sans écraser les données ni recalculer les notes finales. Le contrat existant et les anciens résultats restent compatibles ; la sauvegarde technique V1 est identique structurellement mais nécessite cette version ou une version ultérieure pour restaurer les nouvelles publications intermédiaires. Le futur export LMS sélectionnera exclusivement les résultats `publication_kind=final` avec score final publié ; le provisoire ne doit jamais être converti en note Moodle.

## Cartes d’évaluateurs du dashboard (05.3.5.8)

Le rendu de Participant history associe la progression composite, les règles de notation et les résultats via l’identifiant stable de l’évaluateur. Les actions d’affectation et de collecte Juice Shop restent basées sur le contexte de session et la révision pédagogique ; elles sont placées dans la carte de l’adaptateur `juice_shop` sans fusion des domaines. Une carte de secours rend ces actions accessibles en l’absence de définition ou de réponse d’évaluation. L’historique global de session conserve sa pagination existante ; ses résultats sont distribués côté interface dans les cartes correspondantes, y compris les évaluateurs historiques. Aucun changement d’API ou de stockage.
