# Revue d'architecture et point d'arrêt — 05.4.0

**Objectif :** décider si le socle est suffisamment clair et stable pour introduire la description du parcours pratique, puis intégrer Moodle. La décision n'est pas une qualification de sécurité, de capacité ou de disponibilité commerciale. Référence fonctionnelle : 05.3.6.4.2 ; date : 23 décembre 2026.

## 1. Conclusion d'architecture

Le modèle actuel est **adapté à un prototype de formation pratique locale et à son évolution incrémentale**. Ne pas réécrire les moteurs existants : les principaux axes de séparation sont déjà matérialisés par les manifestes, les révisions d'affectation, le registre d'évaluateurs, le stockage des preuves et deux projections différentes. L'insuffisance identifiée est d'abord conceptuelle et documentaire : le modèle ne sait pas encore décrire clairement le travail attendu indépendamment de ce qui est collecté ou évalué. Ajouter les consignes dans les objets existants sans délimiter leurs responsabilités compromettrait la cohérence.

La recommandation est donc de stabiliser les termes et les contrats, sans migration, puis d'établir le contrat descriptif dans un sprint distinct. Le [modèle conceptuel](DOMAIN-MODEL.md) et [ADR-0005](ADR-0005.md) constituent la décision à relire avant la suite.

## 1.1. Appréciation architecturale : 82 / 100

Cette note est une appréciation argumentée de conception sur la baseline locale, établie à partir des sources, contrats, tests et limites identifiées dans la revue. Ce n'est pas une métrique normalisée, un audit de cybersécurité indépendant ni une mesure de capacité commerciale. Les critères et leur pondération sont une proposition de revue architecturale GHDE-Labs ; ils peuvent être discutés par le concepteur.

| Critère | Maximum | Note | Justification de la note / manque principal |
|---|---:|---:|---|
| Séparation des domaines et responsabilités | 20 | 18 | Catalogue, runtime, collecte, évaluation et projections séparés ; noms techniques historiques et absence du contrat d'activité distinct. |
| Modèle de données, identité et cycle de vie | 20 | 17 | Session stable, révisions, retrait et historique ; multi-version technique et restauration exhaustive non démontrées. |
| Qualité du modèle d'évaluation et traçabilité | 20 | 18 | Types réutilisables, sélection individuelle, points et preuves, publication provisoire/finale, deux composites ; pas de clôture globale figée pour restitution externe. |
| Extensibilité et intégration future | 15 | 11 | Contrats modulaires, fonctionnement autonome, frontière pédagogique proposée ; fournisseur automatique APPSEC spécifique, contrat de consignes et d'identités LMS encore à concevoir. |
| Sûreté de l'architecture et exploitabilité | 15 | 9 | Contrôles d'accès, passerelle, séparation des sessions et traces ; mode online non livré, contention SQLite, reprise, qualification réseau et déploiement multi-utilisateurs non établis. |
| Maintenabilité, documentation et vérifiabilité | 10 | 9 | Contrats YAML, ADR, schémas et tests de régression ; UI et services encore partiellement couplés aux stores concrets, recette réelle à faire. |
| **Total** | **100** | **82** | **Socle solide pour poursuivre, conditionné à la validation du modèle et de la recette.** |

Interprétation : la note justifie de **conserver** le socle actuel, sans réécriture généralisée, puis de traiter les écarts par lots. Elle ne justifie pas de passer immédiatement à Moodle, de déployer en ligne, ni de considérer le prototype prêt à vendre. Les points perdus ne doivent pas être récupérés en ajoutant des fonctionnalités sans clarifier leur propriété. La première amélioration est le contrat de description pédagogique ; la suivante est le contrat de restitution finale puis le mapping LMS. L'exploitabilité commerciale et la sécurité nécessitent des tests et décisions propres avant déploiement.

## 2. Revue par responsabilité

| Axe | Constat d'après le code et les manifestes | Verdict et décision |
|---|---|---|
| Catalogue vs runtime | lab.yaml + Compose, ressources observées, projet par session | Bonne séparation ; garder modèle stable, mesurer capacités réelles. |
| Identité et affectation | groups/participants/memberships, session UUID, retrait et révisions | Bon ancrage local ; futur mapping Moodle sans duplicat, politique de synchronisation à définir. |
| Définition d'activité | learning.yaml contient des profils techniques, pas un vrai modèle des tâches attendues | Lacune assumée ; modèle d'activité séparé dans un sprint suivant. |
| Preuve vs note | learning store et blobs, références de preuve de résultat | Bonne séparation ; maintenir l'intégrité, pas de note à partir d'une simple copie non évaluée. |
| Type / définition / résultat | EvaluationCatalog, registre, règles et résultats versionnés ; deux types actifs | Bonne extension ; ne pas créer un type par lab. Besoins code/fichiers/config auto hors périmètre. |
| Sélection individuelle | défauts catalogue et sélection révisionnée par session | Bon principe ; ne pas déplacer la personnalisation au groupe pour le confort UI. |
| Mesure vs jugement | CompositeProgressEngine et CompositeGradeEngine + poids distincts | Bonne séparation mathématique. Clarifier que la couverture de correction n'est pas la réalisation du travail. |
| Publication / demandes | résultat, transitions, publication provisoire, demandes liées et clôture | Bonne séparation ; besoin futur de clôture commerciale et contrat de remise définitive. |
| Documents / corrections / chat | flux et historiques dédiés | Conserver ; aucune obligation d'évaluer un fichier simplement parce qu'il est livré. |
| Exports | archive pédagogique lisible ; backup technique distinct | Bon découplage, mais restauration intégrale de toutes les tables et des volumes non garantie par l'archive pédagogique ou backup technique V3. |
| LMS | seules références externes dans contracts.py | Ne pas construire un couplage direct ; intégration non livrée. |
| UI / métier | UI native, services applicatifs, logique serveur, routes stables | Correct pour le prototype ; renforcer lisibilité, modularité JS et tests end-to-end. |

## 3. Traçabilité de l'audit

Les modules suivants ont été utilisés comme références. Les chemins relatifs sont donnés pour faciliter la revue dans le dépôt ; les diagrammes schématisent les relations, et ne remplacent ni les contraintes SQL ni le code.

| Sujet | Source actuelle à comparer au contrat |
|---|---|
| Catalogue, cycle de vie, modèle session | src/ghde_labs/models.py, storage.py, session_manager.py, docker_backend.py ; docs/architecture/SESSION-CONTRACT.md |
| Affectation et sélection objectifs | learning/assignments.py, learning/appsec.py, application/group_management.py |
| Collectes | learning/manifest.py, learning/engine.py, learning/collectors.py, learning/repository.py et learning/artifacts.py |
| Évaluation | learning/evaluation/catalog.py, registry.py, engine.py, repository.py et evaluators/ |
| Projections | application/composite_progress.py, application/composite_grade.py, application/participant_progress.py |
| Requêtes de correction | application/evaluation_requests.py |
| Archives/snapshot | application/workspace_export.py, learning_archive.py, pedagogical_archive.py, pedagogical_report.py |
| Accès | web/participant_app.py, web/gateway.py, application/participant_access.py, infrastructure/adapters/participant_access.py |
| UI trainer et participant | web/templates/learning.html, base.html, participant_portal.html ; web/static/js/learning.js, evaluation.js ; web/static/participant/portal.js |
| Intégration future | integrations/contracts.py |

Les chemins abrégés dans ce tableau sont relatifs à src/ghde_labs. Les fichiers d'exemple APPSEC dans labs/ sont le contrat déclaré, pas une preuve de l'état réel d'une session. Un résultat historique est la preuve du calcul réalisé, non une autorisation de réécrire les règles ou la sélection actuelle.

## 4. Invariants et périmètre de modification

- Les manifests lab, learning et evaluation, les schemas JSON, images, fichiers Python de runtime, routes, méthodes, transactions, clés et hashes canoniques ne changent pas en 05.4.0.
- Le navigateur formateur reste administration privée ; le portail participant expose uniquement la session autorisée. Aucune modification du périmètre réseau ou des mécanismes de contrôle.
- Les renames UI ne changent pas les IDs DOM, fragments de navigation, paramètres exercise_id/attempt_id, champs JSON, identifiants APPSEC, bases ou ZIP d'historique.
- L'évaluation ne devient pas un mécanisme d'exécution de commandes ou de notation arbitraire depuis le client. Les deux types existants et toutes leurs règles restent inchangés.
- Conservation du travail : aucune destruction, remise à zéro, reconstruction Docker, migration DB, installation de nouvelles dépendances runtime ou suppression de fichier appartenant à la baseline.

## 5. Dette et risques à traiter par étapes

| Priorité | Risque concret | Action / étape |
|---|---|---|
| P0 avant contenu | Confondre activité à faire avec profil de collecte ou barème ; changer le hash pour une consigne | Validation de ce modèle puis contrat descriptif autonome. |
| P0 avant contenu | Qualifier « progression globale » de réalisation du parcours alors que les mesures sont hétérogènes | Libellés de suivi et couverture ; validation formateur/participant. |
| P0 avant Moodle | Projection composite susceptible de changer après révision de sélection/règles/poids ; pas de clôture globale figée | Définir résultat officiel, portée externe, états, historisation, export idempotent après contenu. |
| P0 avant Moodle | Duplication identité/groupe et confusion des notes | Politique de source d'identité pour groupes associés, mapping stable, synchronisation explicite ; Moodle garde ses propres évaluations. |
| P1 avant usage à plus grande échelle | SQLite partagé, verrou local, tâches en mémoire, dépendance au processus et aux stores concrets | Mesurer contention, reprise d'incident et sauvegarde ; ne pas annoncer un mode distribué. |
| P1 avant formation réelle | Tags externes latest, état runtime fluctuant et relevés dépendants de la version des applications | Pinning/versionnement, recette d'image, tests de référence et capacité réelle. |
| P1 avant formation réelle | Archive pédagogique ≠ backup exhaustif ; restauration des demandes et volumes non garantie | Plan de sauvegarde cohérent, test de restauration complet hors production, procédure rétention. |
| P0 avant accès non fiable/commercial | Mode online non livré ; réseau LAN et isolation non prouvés par un PASS de diagnostic | Qualification réseau et sécurité, contrôle d'accès, TLS, rétention, limites de stockage, supervision et test d'isolement ; voir SECURITY.md. |
| P2 | Noms techniques historiques exercise/attempt, JS monolithique | Documenter, préserver compatibilité ; refactoring interne avec tests contractuels uniquement si besoin justifié. |

Les priorités correspondent à des jalons, pas à une affirmation que tous les autres risques sont acceptés. Aucun risque de production n'est déclaré résolu par ce document.

## 6. Recette et décision de passage

| Contrôle | Critère d'acceptation | Qui / statut |
|---|---|---|
| Contrats YAML | Chaque fichier et champ structurant expliqué, liens et priorité des règles clarifiés | Document livré ; validation concepteur requise |
| Vocabulaire | Une définition par terme ; pas de confusion profil/exercice, relevé/note, type/définition, progression/note | Document livré ; validation concepteur requise |
| Modèle actuel | Diagrammes concordants avec manifestes, modules, clés et règles | Revue statique effectuée ; validation concepteur requise |
| Compatibilité | Comparaison du patch : aucune modification des fichiers cœur, images, manifestes, API ou schémas ; aucune suppression | Vérification de livraison |
| Régressions | Suite Python unitaire existante et tests JS de navigation, publications, progression, chat et archives | Résultats de livraison ci-dessous |
| Test Windows/Docker | Installation par-dessus 05.3.6.4.2 sur copie/sauvegarde, sans reconstruction ni migration, mêmes sessions, artefacts et résultats | À réaliser par GHDE Formation |
| Parcours UI | Learning : demandes, suivi, évaluation, artefacts et archives ; profil de collecte et historique accessibles ; 2 évaluateurs actifs visibles | À réaliser par GHDE Formation |
| Calcul manuel | Couverture de critères indépendante des points ; publication partielle existante, historique et demande attachée | Recette locale à réaliser |
| Calcul automatique | Actualisation directe de suivi dans le portail, collecte et publication formateur distinctes | Recette locale à réaliser |
| Cohérence du portail | Terminologie compréhensible, données limitées à la session, notes déjà publiées inchangées | À réaliser par GHDE Formation |
| Validation formelle | Accord sur les mots, la frontière de l'activité pédagogique future et le traitement des limites | **En attente de l'accord de Gratien** |

La validation est **conditionnelle**, non un « 100 % » absolu garanti sans recette. Aucun développement de la description pédagogique ni de Moodle avant accord explicite. Pour reproduire la recette et vérifier les labels, voir [INSTALL-SPRINT-05.4.0.md](../../INSTALL-SPRINT-05.4.0.md).

### Résultats de validation de livraison

Suite Python unitaire : **388 tests réussis** (suite existante de 385 tests, deux assertions de version de cache actualisées suite aux changements JS, plus trois vérifications du vocabulaire/contrat). Neuf scripts de tests JavaScript : **9/9 réussis**. Les trois contrôles de vocabulaire ont également été exécutés seuls après finalisation des termes. Les suites utilisent les fixtures et doubles de test existants ; elles ne certifient pas un Docker Desktop Windows réel.

Comparaison binaire avec 05.3.6.4.2 : aucun fichier supprimé ; seuls HTML/JS de présentation, documentation, sources des diagrammes et HTML générés, script de documentation et tests ciblés sont modifiés. Les sources Python du package, manifestes, schemas, API, Docker, configurations et fichiers runtime ne sont pas inclus dans le patch. Les documents sont générés avec Pandoc et Graphviz ; la lecture réelle dans votre navigateur, le déploiement Windows et l’approbation du modèle restent à vérifier.
