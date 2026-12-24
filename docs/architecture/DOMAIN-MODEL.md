# Modèle conceptuel et vocabulaire de référence — 05.4.0

**Statut :** description de l'existant 05.3.6.4.2, consolidée au sprint 05.4.0. Les décisions prospectives sont identifiées « cible, non implémentée ». Ce chapitre prime sur les appellations historiques, pas sur les formats de données existants. Le terme *Learning* reste le nom de l'espace de suivi formateur, et non le nom d'une entité ou d'un moteur unique.

## 1. Le principe directeur

Un lab est un environnement pratique versionné, pas une formation Moodle. Une affectation donne accès à un lab pour un participant et un groupe. Une session matérialise cette affectation et porte l'historique, même sans conteneur démarré. L'activité pédagogique dit **quoi faire** ; le collecteur relève **ce qui est observable** ; l'évaluation décide **ce que cela vaut** ; les projections montrent **où l'on en est** et **quelle note a été publiée**. Ces responsabilités ne doivent pas se substituer les unes aux autres.

![Carte des domaines actuels et frontière pédagogique future](../diagrams/domain.png)

## 2. Dictionnaire normatif

| Concept français | Terme UI anglais | Identifiant technique existant | Définition et limite |
|---|---|---|---|
| Catalogue des labs | Lab catalogue | `lab.yaml`, lab ID/version | Définitions techniques versionnées ; ne porte pas les notes individuelles. |
| Lab | Lab | `lab_id`, `lab_version` | Modèle réutilisable des services, accès et paramètres ; n'est pas le conteneur d'un élève. |
| Groupe / participant | Group / participant | `groups`, `participants`, `memberships` | Identités et appartenance ; le groupe n'est pas propriétaire d'un barème individuel. |
| Affectation de lab | Lab assignment | triplet groupe/participant/lab, session UUID | Droit et contexte persistant d'un participant ; retrait réversible distinct de la destruction Docker. |
| Session | Session | `sessions.id` | Instance logique de l'affectation, avec état de cycle de vie, ressources runtime et historique. Pas synonyme de navigateur connecté. |
| Environnement d'exécution | Environment / runtime | Docker Compose, `session_resources` | Services/lab de la session ; observation physique distincte de l'état SQLite. |
| Objectifs suivis APPSEC | Assigned objectives | `teaching_assignment_revisions`, projection APPSEC | Sélection de challenges suivis pour la session. N'est ni une consigne détaillée ni une grille de notation. |
| Profil de collecte | Collection profile | `learning.yaml: exercises[]`, `exercise_id` | Déclaration de données à relever, groupe des collecteurs. Le mot exercise est historique ; un profil de collecte n'est pas nécessairement un TP. |
| Collecteur | Collector | `collectors[]`, `collector_id`, type | Mécanisme de lecture/copie déclaré. Ne calcule pas une note et ne décide pas d'un objectif pédagogique. |
| Relevé / enregistrement de collecte | Collection record | `learning_attempts`, `attempt_id`, `learning_events` | Trace horodatée d'une collecte ou d'une saisie historique. Fige le contexte technique ; ne compte pas les essais d'un challenge. « Collection history » remplace « Attempt history » dans le dashboard. |
| Artefact | Artifact | `learning_artifacts` + blob | Copie stockée d'un fichier/dossier ou observation sérialisée, avec origine, hash/taille ; peut être une preuve liée à une évaluation, mais n'est pas une note. |
| Capture workspace | Workspace snapshot | `GHDE-SYSTEM-WORKSPACE-SNAPSHOT` | Collecte standard distincte des profils du catalogue ; récupère le travail dans les racines autorisées. Le workspace actif reste dans l'environnement. |
| Ressource / document envoyé | Resource / document delivery | `ressources/`, `learning_document_deliveries` | Supports ou fichiers remis ; différent du travail de l'élève et du corrigé. |
| Corrigé publié | Released correction | `correction/`, `learning_correction_releases` | Corrigé privé jusqu'à remise explicite ; ne doit pas être diffusé via une référence publique à une ressource. |
| Type d'évaluateur | Evaluator type | `juice_shop`, `manual_rubric` | Implémentation de calcul/validation dans le registre. Aucun script arbitraire fourni par un participant. |
| Définition d'évaluation | Evaluation definition | `evaluation.yaml: evaluations[]`, `evaluation_id` | Instance configurée d'un type : titre personnalisé, objectifs, règles, seuil, critères. Plusieurs définitions du même type sont possibles sous réserve des validations du catalogue. |
| Affectation d'évaluation | Assigned evaluation | `evaluation_selection_revisions_v1` | Active/désactive une définition pour la session ; distincte de l'affectation du lab, ne supprime pas l'historique. |
| Barème / grille | Scoring rules / rubric | `evaluation_rule_revisions_v1` | Règles versionnées de notation ; un critère manuel n'est pas automatiquement un exercice ou un livrable. |
| Résultat d'évaluation | Evaluation result | `evaluation_results_v1` | Version horodatée, points, note %, contexte et références de preuves ; calcul et diffusion sont deux opérations distinctes. |
| Demande d'évaluation | Evaluation request | `evaluation_requests_v1` | Demande de correction/réévaluation de critères manuels, liée au contexte et éventuellement à une capture. N'est pas une note et ne la publie pas. |
| Progression suivie | Tracked progress | `CompositeProgressEngine` | Indicateurs : challenges résolus et critères évalués. Pour le manuel, mesure la couverture d'évaluation par le formateur, **pas** le volume de travail réalisé. |
| Note composite du lab | Composite grade | `CompositeGradeEngine` | Projection pondérée de résultats publiés et applicables ; pas un type d'évaluateur, pas une troisième évaluation assignable. |
| Archive pédagogique | Learning archive | `pedagogical_archive.py`, `pedagogical_report.py` | Dossier lisible, preuves et historiques selon sélection ; indépendant de la sauvegarde technique. |
| Description/activité pédagogique | Learning activity | **Cible, non implémentée** | Tâche annoncée à l'apprenant : objectifs formulés, consignes, livrables et ressources, éventuellement liens vers les définitions de collecte et d'évaluation existantes. |
| LMS | Moodle (optionnel) | `integrations/contracts.py` | Futur partenaire pour identité, cours et carnet de notes ; aucune synchronisation livrée. |

Ne pas introduire « profil pédagogique » comme entité obligatoire supplémentaire. Ne pas renommer les tables, IDs, événements ou champs historiques en 05.4.0 : les adaptateurs, manifestes, archives et tests existants les utilisent. Le mot *évaluateur* est conservé dans les boutons d'affectation courants ; le type technique et la définition affectable demeurent distincts dans l'architecture.

## 3. Relations et cardinalités

- Un catalogue contient plusieurs labs. Chaque définition chargée est identifiée par ID/version ; le système actuel n'est pas un dépôt multi-version complet des images et manifestes historiques.
- Un participant peut appartenir à plusieurs groupes ; un groupe comprend plusieurs participants. Le triplet groupe + participant + lab est unique dans SQLite. Une affectation restaurée retrouve sa session/historique, elle ne crée pas une deuxième identité pour le même triplet.
- Une session référence une version du lab. Elle peut exister en NEW ou DESTROYED sans projet Docker actif. Les IDs Docker et les ports changent ; ni l'évaluation ni le chat ne prennent le port comme identifiant métier.
- Un lab peut déclarer zéro ou plusieurs profils de collecte ; chacun peut déclarer plusieurs collecteurs. Les IDs de profil/collecteur sont interprétés dans le contexte du lab et du profil, pas comme identités Moodle globales. La capture standard est une exception interne.
- Une session + un profil peuvent produire plusieurs enregistrements (numéro croissant), avec zéro ou plusieurs événements, artefacts et anciens assessments. La preuve reste une copie enregistrée, pas le fichier actif ; le hash relie le résultat à son contexte.
- Un lab peut déclarer zéro ou plusieurs définitions d'évaluation. Chaque définition appartient à un seul type enregistré. Le type Juice Shop actuel est spécifiquement validé pour APPSEC et le profil de progression affectée ; il n’est pas un évaluateur automatique universel. Les valeurs par défaut du catalogue initialisent la sélection ; la session peut modifier sa sélection sans modifier les autres participants. Les règles suivent les portées et révisions documentées par le moteur.
- Une définition assignée peut produire zéro ou plusieurs résultats pour une session ; un résultat appartient à une session et une définition, fige les règles/contexte et peut référencer plusieurs preuves. Une preuve peut être utilisée dans plusieurs résultats. Les demandes manuelles peuvent viser plusieurs critères ; une seule demande ouverte par session et définition.
- La progression et la note composite sont des **projections** recalculées sur la sélection active ; les poids ont des révisions indépendantes. Elles n'ajoutent pas de résultat à l'historique d'un évaluateur, et une note composite n'est pas un état supplémentaire de session.
- La consultation UI (filtre participant) n'est pas la sélection des cibles d'action de groupe. Le portail participant ne doit pas interpréter le filtre formateur comme une autorisation d'accès.

## 4. Responsabilités et sources de vérité

| Domaine | Autorité / écritures | Lectures et sorties | Ne doit pas faire |
|---|---|---|---|
| Catalogue et runtime | Manifestes lab/Compose ; manager pour exécution ; session manager pour transitions | disponibilité, santé, services et état observé | attribuer des points ; modifier la pédagogie |
| Identité / affectation | Gestion des groupes, membres, sessions ; SQLite | identité stable, contexte, retrait/restauration | se baser sur les noms d'instances Docker |
| Objectifs APPSEC | Service des affectations/révisions et catalogue fournisseur observé | sélection effective par session | changer arbitrairement l'image ou attribuer une note |
| Accès | Invitations, grants, passerelle, contrôle session côté serveur | origine/ticket, applications autorisées | exposer les autres sessions, la DB ou corrigés privés |
| Collecte | LearningEngine, CollectionEngine, adaptateur runtime, store artefact | relevé, métadonnées, preuve horodatée | évaluer ou publier selon le seul état d'une collecte |
| Évaluation | EvaluationEngine, registre/type, règles et résultats | points, critères, états, preuves, feedback | faire du navigateur la source de points ; modifier un résultat historique |
| Suivi | CompositeProgressEngine + observations | indicateurs pondérés | publier une note, faire croire à un achèvement pédagogique certifié |
| Note composite | CompositeGradeEngine + résultats publiés courants | note provisoire/finale | collecter, lancer une correction ou créer un nouveau barème |
| Demandes | EvaluationRequests et store | file d'attente et clôture liée à une publication | se substituer à la validation/publication |
| Échange / communication | services documentaires, corrigés, messagerie | fichiers transmis, historiques, conversations | créer une évaluation ou un droit de voir d'autres travaux |
| Archives | exporteurs, stockages et contrôles d'intégrité | rapports et ZIP ; sauvegarde technique à part | présenter un dossier HTML comme une restauration complète |
| Activités pédagogiques (cible) | définition de lab séparée et personnalisation autorisée future | vue participant des consignes/livrables | dupliquer objectives, collecte, résultat, pondérations |
| Connecteur Moodle (cible) | mappages externes et contrat de restitution | identité associée, transfert officiel de note ; éventuelle vue consolidée | remplacer les preuves, donner accès directement à la DB ou être exigé pour le présentiel |

Les dépendances sont orientées : le web appelle les services applicatifs ; ceux-ci utilisent les moteurs et leurs ports/adaptateurs. Plusieurs services utilisent encore directement les stores SQLite ; c'est une architecture modulaire locale, pas une architecture hexagonale parfaitement pure ni une fédération de microservices.

## 5. Exemple réel : GHDE-APPSEC-001

Le chapitre [contrats YAML](YAML-CONTRACTS.md) expose le détail champ par champ, les règles de résolution et les conséquences de modification. Dans `labs/GHDE-APPSEC-001/` :

| Fichier / ID | Fonction actuelle |
|---|---|
| `lab.yaml` + `compose.yaml` | environnement de travail et applications hébergées |
| `learning.yaml` (schema 1, learning_version 0.3.2-draft) | profils de collecte et observations |
| `APPSEC-EVIDENCE` | saisies/preuves historiques ; pas une grille manuelle |
| `APPSEC-COLLECT-DEMO`, `APPSEC-WORKSPACE-DEMO` | exemples de collecte ; ne constituent pas des TP obligatoires |
| `APPSEC-JUICE-CATALOGUE` | observation de référence du catalogue de challenges |
| `APPSEC-JUICE-INTRO` | exemple de collecte déclarée |
| `APPSEC-JUICE-ASSIGNED` / `juice-progress` | relevé de progression des challenges affectés |
| Profils WebGoat historiques | conservés pour compatibilité ; collecte de progression WebGoat retirée de l'interface active |
| `evaluation.yaml` (schema 2) / `appsec-evaluation` | définition par défaut, type `juice_shop`, référence au profil `APPSEC-JUICE-ASSIGNED` et au collecteur `juice-progress` ; objectifs affectés et pondération de difficulté |
| `appsec-report` | définition optionnelle, type `manual_rubric`, titre/grille personnalisables, sans dépendance obligatoire au profil de collecte |
| `GHDE-SYSTEM-WORKSPACE-SNAPSHOT` (hors manifeste) | profil système pour capture du travail, pas une troisième évaluation |

Exemple de séquence : attribuer APPSEC à Alice crée sa session ; affecter les deux définitions d'évaluation ; choisir ses challenges et, si nécessaire, adapter sa grille. Le formateur collecte les observations et/ou crée une capture workspace. Évaluer Juice Shop produit un nouveau résultat à partir de preuve fraîche ; une requête de correction peut inviter le formateur à examiner le rapport et saisir des points. Les preuves peuvent être attachées à des critères, mais la grille accepte également une appréciation sans artefact attaché. Publier les résultats rend les notes visibles ; la note composite utilise ces publications. Le participant peut actualiser son suivi Juice Shop indépendamment de la collecte formateur : cela ne déclenche ni nouveau relevé persistant, ni évaluation, ni publication. La fermeture d'une demande reste explicite.

## 6. Deux calculs, deux significations

![Flux d'observation, d'évaluation et de publication](../diagrams/learning.png)

### 6.1 Progression suivie

Le taux Juice Shop = résolus / disponibles, sans pondération de difficulté. Les challenges désactivés sont exclus ; les introuvables/inconnus sont signalés et ne sont pas assimilés à des échecs. Si aucun objectif n'est mesurable, pas de pourcentage. Le taux manuel = critères évalués / critères affectés, 0 point étant un critère **évalué** ; un critère non évalué a des points null. Un brouillon courant peut modifier cette couverture avant publication de note. Une modification de contexte rend l'ancien relevé/grille non applicable au calcul courant ; l'historique demeure.

La progression composite = somme des ratios des indicateurs multipliés par leurs poids positifs / somme des poids positifs. Pas de valeur globale si un indicateur requis n'est pas mesurable ; un relevé partiel peut donner un taux signalé comme partiel. Poids égaux en l'absence de réglage applicable. Poids nul exclut le composant de l'agrégat, pas de l'affectation. Arrondi au centième à partir des ratios bruts.

Exemple : Juice Shop 3/12 = 25 %, manuel 2/3 = 66,67 %, mêmes poids : 45,83 %. Cela signifie **45,83 % de suivi composite**, pas 45,83 % des compétences acquises ni 45,83 % du temps de travail. Un examinateur peut avoir évalué tous les critères à zéro : suivi manuel 100 %, note 0 %. C'est intentionnel.

### 6.2 Note publiée

- Juice Shop attribue les points aux challenges résolus, aucun point aux challenges disponibles non résolus ; désactivés exclus du barème, manquants/inconnus bloquent une évaluation finale exploitable.
- Manuel : total des points accordés sur **la grille active entière**. Des critères non évalués restent null et contribuent zéro au numérateur provisoire ; ils ne sont pas retirés du dénominateur. Exemple : un critère évalué à 10 points sur une grille de 100 points, les autres en attente = 10 % provisoire, pas 100 %. Pas de note officielle tant que la procédure finale n'est pas accomplie.
- La note composite utilise les fractions points acquis / points maximum des publications courantes applicables, selon ses propres poids. Un composant requis non publié n'a pas de note (null), mais son poids reste au dénominateur du score provisoire s'il existe au moins une publication applicable. Sans publication applicable : pas de note. Tous les composants de poids positif doivent être finaux pour afficher une note composite finale. Un résultat 0 publié est une mesure et non une absence.
- Exemple : une note Juice Shop publiée de 18,75 % exact, une note manuelle provisoire de 45 %, poids égaux : note composite provisoire = 31,88 %. Si aucun résultat manuel n'est encore publié, = 9,38 % provisoire, composant manuel en attente ; si aucun n'est publié, « en attente ». Ce calcul n'utilise pas la progression précédente.
- Modifier le barème, la sélection ou la pondération peut modifier la projection courante. Une note historique n'est pas recalculée rétroactivement. Même une projection finale de la session reste dépendante de sa configuration courante ; elle n'est pas encore un relevé final global verrouillé et exportable vers un LMS.

### 6.3 Cycle de résultat et demande

Calcul → brouillon privé. Publication partielle possible pour un résultat admissible, y compris si tous les critères sont déjà évalués / tous les objectifs calculables : le travail peut être revu. Validation finale puis publication finale sont des actes distincts. Pour passer d'une publication provisoire à une finale, créer une nouvelle version ; ne pas transformer une version historique publiée en résultat différent. Si un résultat est incomplet faute de preuve exploitable, ne pas fabriquer de note ; les états techniques et la validation métier restent distincts. Le participant voit ses publications et détails autorisés, pas les brouillons de résultats ; la progression manuelle peut compter les critères du dernier brouillon courant. L'historique archivé fige les résultats et transitions.

Demande : pending → reviewing → completed ou cancelled. La clôture de la demande exige une nouvelle publication du même contexte couvrant les critères demandés ; une annulation motivée est possible. Le lien dans la carte de l'évaluation évite de changer d'écran, et n'abolit pas la décision du formateur.

## 7. Description pédagogique : frontière proposée, non implémentée

Le problème restant est la présentation du travail attendu au participant, pas une déficience du moteur de note. Une future entité **activité pédagogique** pourrait avoir un identifiant stable du lab, un intitulé, des objectifs formulés, consignes, ressources et livrables attendus. Elle pourrait référencer un ou plusieurs objectifs suivis, profils de collecte et définitions d'évaluation existants, sans les posséder. Une activité pourrait être formative sans évaluation et une évaluation peut porter sur plusieurs activités : pas d'obligation de 1:1.

![Frontières attendues pour le futur contenu et Moodle (non livré)](../diagrams/pedagogy-target.png)

Décision proposée : fichier distinct (nom de travail `pedagogy.yaml`), indépendant de `learning.yaml` et `evaluation.yaml`. Pourquoi : la modification d'une simple consigne ne doit pas invalider une observation ou un score historique par modification du hash du manifeste learning. Une révision des consignes personnalisées devra être distincte des révisions de règles et de sélection. Les références ne doivent pas créer implicitement un évaluateur, un profil ou un barème. Des règles explicites de visibilité gouverneront les ressources ; les corrections resteront privées jusqu'à leur diffusion. Aucun fichier, schéma, endpoint, éditeur ou table de pédagogie n'est ajouté au code 05.4.0. Les cardinalités de cette partie sont une proposition à entériner avant implémentation.

## 8. LMS : plus tard, sans recouvrement

En présentiel autonome, GHDE-Labs reste utilisable sans Moodle. Si Moodle est associé à une formation, il peut devenir la source d'identité des groupes associés, gérer les cours, supports, QCM et H5P ; cette politique de mappage sera décidée séparément. GHDE-Labs demeure source des preuves et de la note pratique. Une fusion d'affichage n'implique pas que GHDE-Labs recalcule les évaluations Moodle. La remise d'une note finale nécessitera un contrat de résultat versionné (échelle, identités, source, état définitif, traçabilité, idempotence, droits), non une copie de DB. Les publications partielles doivent rester distinguées de la note officielle. Aucun mécanisme d'intégration n'est livré aujourd'hui. La future instance de développement Moodle sera indépendante, après validation du modèle puis du contenu pédagogique.

## 9. Règles de stabilité

Les identifiants de lab, profil, collecteur, évaluation, critère, session et résultat ont des rôles différents ; une traduction de libellé ne modifie aucun ID. Le terme historique exercise dans CLI/API/SQLite/YAML reste supporté ; les anciens rapports et archives peuvent garder leur vocabulaire d'origine. Ne jamais fabriquer une révision d'évaluation pour une modification purement documentaire. Ne pas supprimer un artefact référencé. Ne pas contourner les protections existantes via une nouvelle interface. Voir [ADR-0005](ADR-0005.md), [modèle de données](DATA-MODEL.md) et [revue de conception](ARCHITECTURE-REVIEW.md).
