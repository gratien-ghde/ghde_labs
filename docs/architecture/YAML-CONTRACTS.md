# Contrats YAML : responsabilité de chaque fichier

> Complément 05.4.2.1 révision 2 : les chemins deliverables de pedagogy.yaml
> définissent les données à collecter pour les évaluateurs fichier liés aux
> activités actives, sans duplication dans evaluation.yaml. Voir
> [EVALUATOR-WORKSPACE.md](EVALUATOR-WORKSPACE.md).

> Complément 05.4.1 : le nouveau manifeste facultatif `pedagogy.yaml` est implémenté. Voir [le contrat pédagogique](PEDAGOGY.md) pour son schéma, ses références et ses révisions. Les descriptions prospectives de ce fichier correspondent à 05.4.0.

> Complément 05.4.2 : le manifeste facultatif `evaluation-policy.yaml` décrit des choix de workflow, sans déclenchement ni publication automatique. Voir [le contrat de politique](EVALUATION-POLICY.md).

**Référence :** fichiers réellement présents à 05.4.0, inchangés par le sprint. Les YAML sont des définitions déclaratives conçues et versionnées par le concepteur de lab. Ils ne sont pas la base de données des participants ni des résultats. Les descriptions YAML historiques ne constituent pas encore un document de consignes participant.

## 1. Carte des fichiers

| Fichier | Question à laquelle il répond | Qui le modifie normalement ? | Source de vérité pour |
|---|---|---|---|
| `labs/<ID>/lab.yaml` | Quel lab existe et quelles applications propose-t-il ? | Concepteur du lab | Identité, version, statut, accès et services déclarés |
| `labs/<ID>/compose.yaml` | Quels services et ressources faut-il instancier ? | Concepteur technique / administrateur | Définition du runtime Docker de la session |
| `labs/<ID>/learning.yaml` | Quelles données sait-on recueillir dans ce lab ? | Concepteur des collectes | Profils et collecteurs de preuve, contexte d'observation |
| `labs/<ID>/evaluation.yaml` | Comment noter les travaux / objectifs ? Quelles définitions peuvent être affectées ? | Concepteur de l'évaluation | Valeurs initiales de sélection, types et barèmes/grilles du catalogue |
| `config/deployment.yaml` | Dans quel mode d'accès déployer cette instance ? | Administrateur | Profil de déploiement utilisé par défaut |
| `config/deployment.local.example.yaml` | Exemple de déploiement autonome local | Administrateur (copie/personnalisation éventuelle) | Modèle de fichier, pas une définition de lab |
| `config/deployment.lan.example.yaml` | Exemple de configuration d'un réseau de formation isolé | Administrateur | Modèle conditionnel ; ne prouve pas l'isolement |
| `pedagogy.yaml` | Quelle activité, quelles consignes et quels livrables annoncer ? | Concepteur pédagogique | Description et références pédagogiques (05.4.1). |
| `evaluation-policy.yaml` | Qui devrait déclencher, valider et publier les résultats ? | Concepteur d’évaluation | Intentions de workflow configurables (05.4.2), pas de permission ni de déclenchement. |

Les deux labs APPSEC et OT ont chacun les quatre fichiers de définition de 05.4.0 et les deux manifestes complémentaires de 05.4.1–2. Les schémas JSON dans schemas/ et les validations Python ne sont pas des YAML ; ils définissent les contraintes d'entrée. Ne pas réutiliser un seul fichier YAML pour toutes les responsabilités.

![Dépendances des manifestes et état individuel](../diagrams/yaml-contracts.png)

## 2. lab.yaml — catalogue technique

**Consommateur :** validation.py (chargement du catalogue, normalisation et `schemas/lab.schema.json`), models.py (objet Lab), gestion du catalogue, des sessions et des accès.

| Champ | Sens / contrainte |
|---|---|
| `schema_version` | Version du format déclaré, 1 actuellement. Ne pas confondre avec la version de contenu du lab. |
| `id`, `version` | Identifiant stable et version de la définition. Référencés par les sessions, learning.yaml et evaluation.yaml. |
| `title`, `category`, `language`, `estimated_duration_minutes` | Métadonnées de catalogue, titre requis, autres selon définition. La durée estimée ne déclenche pas automatiquement un arrêt ; ce ne sont pas des activités ou compétences. |
| `status` | planned, development, ready : maturité déclarée du catalogue. Ce n'est pas l'état runtime NEW/RUNNING/STOPPED ni une preuve de qualification. |
| `runtime` | Contrat actuel docker-compose. Le code ne prend pas en charge les VMs ou un backend arbitraire. |
| `compose_file` | Fichier de définition runtime dans le lab. `entrypoint` est une alias historique normalisée par le chargeur ; ne pas fournir les deux. |
| `services` | Noms déclarés de services. Les services réellement exécutés sont ceux du Compose effectif. |
| `access[]` | Points d'accès logiques : service, port interne, type terminal/web/editor, chemin applicatif éventuel. Le port logique ne constitue ni une adresse publique ni un droit d'accès ; résolution et autorisation par les services de session/portail. |
| `resources_target`, `networks`, `hooks` | Métadonnées facultatives du schéma (cibles CPU/RAM/disque, réseaux de référence et clés historiques). Ne pas les assimiler à des limites effectives, réseau effectivement créé ou exécution de hooks : ces champs ne constituent pas un moteur générique d'automatisation dans la baseline. |

Exemple de lecture : APPSEC déclare workstation, Juice Shop et WebGoat (WebWolf via le service WebGoat). OT déclare davantage de services/réseaux cibles que ceux présents dans son Compose : la topologie industrielle n'est pas réalisée. Une déclaration de catalogue ne suffit donc pas à garantir l'environnement.

Modifications : changer le titre du catalogue n'édite pas les notes ; modifier ID/version/services/accès peut affecter la compatibilité des sessions et manifestes associés. Une version différente doit être traitée comme évolution contrôlée, pas comme simple retouche de consigne. Les définitions historiques figées dans les résultats ne conservent pas à elles seules les images et services nécessaires à la reconstruction de toutes les anciennes versions.

## 3. compose.yaml — instanciation effective

**Consommateur :** backend Docker Compose, validation de la définition, manager de sessions. Un projet Compose distinct est utilisé par session. Le moteur d'exécution résout l'état et les ports effectifs ; le dashboard n'autorise pas de modification arbitraire du Compose par le participant.

| Section / champ présent | Rôle |
|---|---|
| `services` et noms | Liste des services à exécuter. Ils doivent correspondre aux usages des points d'accès et collecteurs supportés. |
| `image`, `build`, `pull_policy` | Référence image et éventuelle construction, politique de disponibilité. Les images externes latest ont une dette de reproductibilité. |
| `volumes` | Montages de ressources/stockage du service ; ne sont pas l'archive pédagogique de l'hôte. |
| `ports` | Publication technique du runtime. Le contrat de sécurité actuel repose sur les restrictions existantes ; ce n'est pas une configuration de diffusion Internet. |
| `environment` | Paramètres du service au démarrage ; ne pas y stocker les notes, jetons de portail ou consignes individuelles. |
| `cap_drop`, `security_opt`, `mem_limit`, `cpus`, `pids_limit` | Restrictions et limites des services. Une configuration déclarée ne démontre ni sécurité complète ni consommation réelle. |
| `healthcheck` | État technique de disponibilité du service ; pas un indicateur de réalisation pédagogique. |

Une nouvelle image ou un changement de définition Compose demande une recette runtime spécifique, éventuellement une reconstruction/recréation avec sauvegarde des travaux. Modifier uniquement une grille ou une description ne justifie pas un rebuild Docker. Les YAML sont des fichiers de confiance de l'administrateur : ne pas importer de Compose non vérifiés provenant d'un participant.

## 4. learning.yaml — profils de collecte, pas exercices à réaliser

**Consommateur :** LearningCatalog (learning/manifest.py), schéma learning.schema.json, LearningEngine et CollectionEngine. L'absence de manifeste signifie qu'aucun catalogue de profils propre au lab n'est disponible ; les services système de capture standard suivent leur propre contrat.

| Champ | Sens |
|---|---|
| `schema_version: 1` | Version du format de collecte. |
| `lab_id`, `lab_version` | Doivent correspondre à lab.yaml. |
| `learning_version` | Version logique du manifeste de collecte ; distincte de celle du lab et du package Python. |
| `exercises[]` | Clé historique des profils de collecte. Un profil peut représenter un relevé de catalogue, un ensemble de preuves ou une démonstration ; pas nécessairement un exercice demandé à l'apprenant. |
| `exercises[].id` | Identifiant unique dans le manifeste. Référencé dans l'historique et éventuellement dans evaluation.yaml. L'ID système GHDE-SYSTEM-WORKSPACE-SNAPSHOT est réservé. |
| `title`, `description` | Intitulé et texte explicatif du profil technique. Le champ description n'est pas aujourd'hui la source normative des consignes du participant. |
| `max_score` | Champ historique facultatif associé à l'ancien assessment CLI, distinct des règles du moteur d'évaluation moderne. Ne pas l'utiliser comme second barème. |
| `collectors[]` | Collecteurs déclarés, IDs uniques dans leur profil ; au plus un collecteur progress par profil. |
| `collector.id`, `type`, `description` | Identité, famille d'observation autorisée et description facultative. |
| `service`, `path`, `format`, `port`, `timeout_seconds` | Paramètres techniques selon le type ; validations spécifiques des chemins, services et accès déclarés. |
| `argv`, `user` | Paramètres historiques de collecteurs command/test déclarés par le concepteur de confiance, pas une interface de scripts participant ni d'évaluation automatique de code. |
| `provider`, `challenges` | Métadonnées techniques de collecteur progress, sélection de référence éventuellement déclarée, distincte de la sélection individuelle effective. |

Familles autorisées par le schéma : file, directory, api, command, test, event, manual, progress. Leur simple présence dans le schéma ne garantit pas une stratégie pédagogique ou une évaluation automatique. Le provider actif de progression dans l'interface est Juice Shop ; les profils WebGoat historiques ne sont plus proposés aux nouvelles collectes. Le backend et le normaliseur contrôlent les observations. Aucun collecteur n'accorde de points de lui-même.

**Point important sur le versionnement :** le hash SHA-256 du manifeste learning est calculé à partir du document canonique complet avant retrait des collecteurs WebGoat historiques des nouvelles définitions. Une modification même descriptive peut modifier cette empreinte et rendre un relevé antérieur non applicable à une définition courante. Chaque collecte fige sa définition et l'empreinte ; ne pas retoucher ce fichier pour une simple consigne.

Exemple : dans APPSEC, `APPSEC-JUICE-ASSIGNED` contient le collecteur `juice-progress`. Le profil décrit la source autorisée à observer ; les challenges effectivement choisis par le formateur sont dans les révisions d'affectation de la session. Le profil de collecte `APPSEC-WORKSPACE-DEMO` est une démonstration, tandis que le snapshot standard est généré par le système, hors catalogue. La présence de ces profils ne commande aucun travail supplémentaire à l'apprenant.

## 5. evaluation.yaml — définitions et règles de notation

**Consommateur :** learning/evaluation/catalog.py, registry.py, evaluators/, EvaluationEngine. Validation par le code ; pas de fichier evaluation.schema.json dans la version actuelle. Ce manifeste est facultatif. Définir une évaluation ne lance aucune collecte et ne produit aucun résultat.

### Formats pris en charge

| Format | Contenu et affectation |
|---|---|
| Schema 1 | lab_id, lab_version, evaluation : une définition, sélection par défaut implicite. OT utilise ce format. |
| Schema 2 | lab_id, lab_version, evaluations : 1 à 20 définitions avec IDs uniques ; default_evaluation_ids liste explicite des définitions initialement actives. APPSEC utilise ce format. |

Dans les deux cas, schema_version identifie le format ; lab_id et lab_version doivent correspondre à lab.yaml. Les définitions qui ne sont pas actives par défaut restent disponibles pour affectation individuelle. Le tableau n'est pas l'historique du participant. Il n'existe aucun objet de type composite dans le registre.

| Champ d'une définition | Sens |
|---|---|
| `id` | Identifiant stable de la définition, référencé par la sélection et les résultats historiques. |
| `title` | Intitulé métier (personnalisable pour le manuel par ses règles effectives). |
| `evaluator` | Type enregistré, actuellement juice_shop ou manual_rubric. Une définition réutilise un type ; on ne crée pas un nouveau type en inventant une valeur YAML. |
| `passing_threshold` | Seuil de réussite en pourcentage, pas la progression ni le poids composite. |
| `publication.mode` | Mode manual dans les définitions actuelles ; la notation automatique Juice Shop n'est pas une publication automatique. |
| `exercise_id`, `collector_id`, `objectives` | Pour Juice Shop : lien vers le profil et collecteur assignés, objectifs assigned_challenges. Le type actuel vérifie précisément les IDs APPSEC correspondants et le lab APPSEC ; il n'est pas un adaptateur automatique universel. |
| `scoring.method`, `scoring.weights` | Pour Juice Shop : méthode weighted_difficulty (pondération difficulté), equal (égale) ou custom (poids entiers de 1 à 1000 par difficulté). Ces poids jouent dans le score de cet évaluateur, pas dans la progression ni dans la note composite. |
| `criteria[]` | Pour manual_rubric : ensemble de 1 à 50 critères (id unique, title, max_points entier de 1 à 1000, description facultative), qui spécifie comment juger le travail. Les critères ne sont pas les consignes, et un critère n'est pas forcément un livrable. |

Dans APPSEC, `default_evaluation_ids: [appsec-evaluation]` active initialement Juice Shop. `appsec-report` (Manual evaluation) est disponible sans être obligatoire. Pour OT, le catalogue définit `OT-MANUAL-RUBRIC` en schema 1. Le moteur manuel est réutilisable indépendamment du lab, sans obliger à définir un collecteur de fichier. Il peut lier des preuves déjà enregistrées.

**Ordre de résolution des règles effectives** (EvaluationEngine._rule) : surcharge explicite de la session > surcharge enregistrée au niveau lab > réglages du manifeste YAML. Une révision null permet l'héritage ; la sélection des évaluateurs est un autre historique. Un changement de fichier peut changer le hash du manifeste d'évaluation et le contexte d'applicabilité ; les résultats historiques restent immuables. Créer une nouvelle définition/critère demande un ID stable et une décision explicite sur la compatibilité des travaux déjà évalués.

## 6. deployment*.yaml — déploiement global de l'instance

**Consommateur :** Deployment.load/validate, dashboard, portail, passerelle, diagnostic de déploiement. Ce fichier ne contient ni cours ni score ni identité ; il décrit une instance GHDE-Labs sur un hôte.

| Champ | Sens |
|---|---|
| `mode` | local-demo (repli de démonstration), local (portail/passerelle local), lan (formation isolée sous conditions), online (réservé et non autorisé par cette version). |
| `public_base_url` | Origine du portail utilisée pour les liens participants. |
| `bind_host`, `port` | Adresse et port du listener participant. Le dashboard d'administration est distinct. |
| `app_domain` | Domaine d'origine applicative du portail/passerelle, afin de distinguer les accès. |
| `lan_cidr`, `lan_isolation_verified` | Paramètres du mode LAN : périmètre et attestation manuelle de vérification ; n'instaurent pas à eux seuls un confinement. |

Le fichier actif est choisi par deployment.yaml ou par le paramètre explicite de démarrage. Les exemples sont des modèles ; une déclaration ne doit jamais être considérée isolément comme une preuve de sécurité. Voir [architecture réseau](NETWORK-ARCHITECTURE.md).

## 7. Ce qui n'a pas sa place dans ces YAML

| Objet | Emplacement réel actuel |
|---|---|
| Groupes, participants, appartenances, sessions, accès | SQLite runtime (import groupe JSON éventuel) |
| Sélection des objectifs/challenges par participant | Révisions d'affectation, projection APPSEC en SQLite |
| Catalogue de challenges observés à partir d'une instance de référence | appsec_catalogues, source/version observée ; pas une liste de points doublonnée dans evaluation.yaml |
| Évaluateurs activés pour une session | evaluation_selection_revisions_v1 (défauts initiaux YAML) |
| Barèmes, critères et titres personnalisés | Révisions de règles SQLite (héritage du YAML) |
| Poids de suivi et poids de note composite | Deux tables de révisions indépendantes ; pas des scoring.weights de l'évaluateur Juice Shop |
| Relevés, artefacts, évaluations, publications, demandes, chat | SQLite et blobs, historiques dédiés |
| Fichiers communs et corrigés | ressources/ et correction/ du lab ; remise contrôlée, suivi en DB |
| Consignes et livrables attendus | **Pas encore de contrat structuré** : futur sprint, distinct des YAML techniques et de notation. |
| Identité et cours Moodle | Futur mapping externe ; pas de fichier moodle.yaml actif ni de connecteur livré. |

### Exemple de décision : quel fichier ou écran changer ?

- Ajouter un nouvel outil logiciel disponible dans le terminal → définition runtime/image et, seulement si nécessaire, déclaration d'accès dans lab.yaml.
- Ajouter un type de preuve autorisé à conserver → profil dans learning.yaml ; pas une note automatiquement.
- Ajouter un critère de qualité de rapport par défaut pour les prochaines formations → définition manuelle dans evaluation.yaml, en maîtrisant les changements de contexte ; ou régler le participant dans le dashboard.
- Donner à Alice une sélection différente de Bob → interface d'affectation individuelle, pas modification du YAML commun.
- Augmenter le poids du rapport dans la note de la session → Configuration des poids de note composite dans Evaluation, pas scoring.weights ni le fichier learning.yaml.
- Envoyer un nouveau document pendant le cours → documents et corrections du dashboard, pas changement de Compose.
- Faire apparaître « Rédiger un rapport de synthèse » et le livrable attendu dans le portail → future description pédagogique ; **ne pas ajouter ces champs à learning.yaml/evaluation.yaml durant 05.4.0**.
- Intégrer Moodle → après validation de la structure pédagogique, via un connecteur dédié, pas dans les manifests de runtime.

## 8. Cohérence, validation et modifications futures

Le concepteur réalise une validation de catalogue et de manifestes, vérifie les références croisées et teste avec une session isolée de référence. Les fichiers sont versionnés avec le code et conservés dans le dépôt. Les révisions individuelles vivent dans le stockage de la session ; une sauvegarde doit prendre ensemble DB et blobs. Ne jamais modifier les YAML d'un lab en cours sans évaluer l'effet sur les contextes, relevés, définitions historiques et notes courantes. La règle de 05.4.0 est simple : aucun des YAML ci-dessus n'a été changé.

Un futur `pedagogy.yaml` ne devra ni dupliquer les sélections de challenges, ni les barèmes, ni les poids, ni les profils de collecte. Sa forme n'est pas arrêtée : ce sera une décision de conception après validation du sprint. Voir [modèle conceptuel](DOMAIN-MODEL.md), [données](DATA-MODEL.md) et [ADR-0005](ADR-0005.md).
