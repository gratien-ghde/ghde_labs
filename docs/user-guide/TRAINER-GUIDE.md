# Manuel formateur — exploitation quotidienne

## 1. Vue d'ensemble

Le dashboard à http://127.0.0.1:8765/ est réservé à l'opérateur sur l'hôte. Les libellés de l'interface actuelle sont principalement en anglais. Le participant ne reçoit jamais cette adresse d'administration.

| Onglet | Utilisation |
|---|---|
| Overview | Vue de synthèse, état persisté et observation Docker |
| Lab catalog | Définition des labs, statut des images, préparation/build/pull |
| Groups & participants | Création/import, affectations, personnalisation, historique |
| Sessions | Provision/start/stop/reset/recreate/destroy, inspection |
| Participant access | Invitations, durée, renouvellement, révocation |
| Learning | Demandes, progression, évaluation, artefacts et archives |
| Messages | Discussions groupe et privées |

### Navigation Learning (05.3.6.4)

Le menu Learning comporte cinq sous-menus, sans changement des règles métier ni des API :

| Sous-menu | Actions existantes |
|---|---|
| Eval requests | File globale, filtres Open / Closed / All, accès à l’évaluation et suivi des demandes. Le badge rouge compte les demandes ouvertes. |
| Progress | Progression composite du groupe et du participant, poids de progression, observations du fournisseur et export JSON. Les observations détaillées sont repliables. |
| Evaluation | Notes composites, choix et affectation des évaluateurs, collecte des objectifs affectés, configuration, notation et publication. Choisir All participants pour les opérations de groupe ; choisir un participant pour les cartes par évaluateur et leurs historiques. |
| Artifacts | Workspace (nouvelle capture et ZIP), Collected artifacts (liste globale filtrable, collecte d'exercice, téléchargements, suppression et tentatives), Documents & corrections (envoi, publication, historiques) et Operations (suivi). |
| Archives | Dossier pédagogique lisible, historique des évaluations JSON, backup et restauration techniques. |

Le contexte Training group / Lab / Participant detail reste commun lors du changement de sous-menu. **Participant detail** désigne le participant consulté ; **Action targets** contient la sélection de sessions utilisée pour les actions collectives et les exports. Les deux sont indépendants. Développer Action targets pour cocher un ou plusieurs participants ou utiliser Select current participant, Select all ou Clear. Sélectionner All participants pour retrouver la vue de groupe sans effacer les cibles cochées. Le changement de groupe ou de lab réinitialise les cibles comme auparavant. Les sous-menus ne changent aucune session, donnée ni note.

Open evaluation depuis la file globale ouvre automatiquement Evaluation, le groupe, le lab, le participant et la carte de l'évaluateur demandé. La demande reste attachée à la carte ; sa clôture ne nécessite pas de revenir à la file. View evaluation d'une demande clôturée consulte uniquement les résultats. Le menu Archives demeure indépendant des opérations de publication pédagogique.

## 2. Préparer un lab et un groupe

1. Dans Lab catalog, ouvrir GHDE-APPSEC-001 et vérifier les images. Préparer les images manquantes. Pour OT, noter son statut planned (seul poste de travail).
2. Dans Groups & participants, développer Create group. Saisir un ID stable en minuscules/chiffres/tirets/underscore et le nom visible. Exemple groupe formation-appsec-test.
3. Sélectionner le groupe. Développer Add participant, saisir p1 et le nom visible. Cocher éventuellement un lab lors de l'ajout. Créer p2 de la même façon.
4. Développer le participant ; utiliser la liste des labs (recherche/checkbox) puis Assign selected labs.
5. Les affectations sont NEW. Aucun conteneur n'a été lancé.
6. Pour import massif : Import JSON → choisir fichier ou coller JSON → Preview import → Confirm import après validation. Exemple dans config/participants.example.json.

Le nom visible du participant appartient à son identité globale ; un changement peut apparaître dans plusieurs groupes. Ne pas réutiliser artificiellement un ancien ID archivé.

## 3. Personnaliser APPSEC

La liste des labs et la configuration pédagogique sont séparées. Sans personnalisation : tous les objectifs Juice Shop/WebGoat. Dans le participant, choisir Configure lab pour APPSEC. Dans Learning, ouvrir le participant, puis Evaluation → Application Security — Juice Shop → Configure challenges. Cette commande ouvre le même dialogue d’affectation que Configure lab dans Groups.

- All : tous les objectifs disponibles ; Selected objectives : uniquement les clés cochées ; None : aucun objectif suivi.
- Load challenge catalogue (ou Refresh challenge catalogue) : le catalogue peut provenir de l'image locale ou d'une session APPSEC RUNNING. Si seuls les exemples s'affichent, charger le catalogue réel. Rechercher par nom/catégorie/clé ; sélectionner les entrées, puis Save selection.
- Les objectifs n'empêchent pas l'accès aux autres challenges dans Juice Shop.
- Instructor-led : configuration adaptable pendant la formation. Une modification est historisée ; recollecter pour actualiser la progression.
- Autonomous : sélection Juice Shop explicite obligatoire, verrouillée après NEW. Ne pas utiliser ce mode pour une formation où des changements sont nécessaires.
- La sélection WebGoat éventuellement visible fait partie de la définition conservée ; aucune collecte WebGoat active, aucune demande de mot de passe à réaliser.

Pour configuration commune : développer Assign or update selected participants, choisir assign ou update, cocher les participants, Configure selected assignments. Cela applique une même configuration à leurs affectations APPSEC, pas une règle universelle au groupe. Vérifier la révision/historique de l'affectation.

## 4. Sessions

1. Aller dans Sessions, filtrer le groupe et le lab, sélectionner la session p1.
2. Provision (ou action de provision des nouvelles sessions du groupe) ; attendre le statut de l'opération.
3. Vérifier RUNNING, puis Inspect / diagnostics pour confirmer les services sains. Les URLs locales peuvent changer.
4. Stop pour une pause sans supprimer les données. Start pour reprendre. Si config modifiée, faire une collecte/export avant Recreate environment.
5. Reset, Recreate environment et Destroy sont destructifs. Lire la confirmation. Le bouton Recreate environment conserve l'affectation et l'UUID mais supprime les travaux non collectés dans le conteneur.
6. En fin de formation, collecter, télécharger, sauvegarder puis Destroy.

Ne pas cliquer en parallèle sur plusieurs opérations longues ; le verrou est global. Attendre la fin dans Recent operations.

## 5. Invitations

Dans Participant access, sélectionner le groupe et la session, définir Access duration (1–720 h, défaut 168), Generate invitation, Copy invitation. Le secret n'est affiché qu'au moment de la génération. Transmettre le lien individuel par un canal privé. Une invitation doit être activée dans les 24 h maximum. Le navigateur conserve son accès jusqu'à la durée autorisée/déconnexion/révocation ; un autre navigateur doit obtenir un nouveau lien.

Le portail participant doit tourner dans une deuxième fenêtre. Pour un participant sur un autre PC, le lien localhost est incorrect ; configurer auparavant le profil LAN maîtrisé. Une invitation peut être créée avant provision, mais les applications restent indisponibles tant que la session n'est pas RUNNING. Revoke retire l'accès ; une nouvelle invitation remplace l'accès précédent. Pour plusieurs labs d'une personne, émettre une invitation propre à chaque session.

## 6. Récupérer le travail du participant

Dans Learning → Artifacts, sélectionner Training group, Lab puis participants dans Action targets. Ne pas confondre cliquer sur un nom (détail) et cocher la cible.

| Action | Résultat |
|---|---|
| Collect workspace | Nouvelle capture standard workspace + ressources du lab |
| Download workspace ZIP | Dernière capture complète ; structure workspace/ et ressources/ |
| Run collection | Nouveau relevé, uniquement collecteurs déclarés du profil choisi |
| Download artifacts of checked participants | Export des artefacts historiques des participants cochés par exercice/tentative |
| Download progress JSON | Données d'observation de progression, pas le workspace |
| Download individuel | Un artefact dans la liste Collected artifacts, sans cocher de cible |

Procédure de contrôle :

1. Demander à p1 de créer workspace/livrable/rapport.txt et workspace/projects/TP01/main.txt dans sa session.
2. Cocher uniquement p1. Collect workspace. Attendre collected dans Artifacts → Operations ; partial/failed indique un problème.
3. Cliquer sur le nom p1. Vérifier la date, le nombre de fichiers et développer Files dans Participant history.
4. Download workspace ZIP. Vérifier les fichiers et manifest.json. Pour plusieurs participants, le ZIP contient une racine participant-<id> par personne.
5. Si un résultat paraît ancien, actualiser la collecte. Un ZIP ne déclenche pas une collecte live. Si la dernière capture n'est pas complète, corriger la cause et recollecter ; ne pas supposer que le ZIP comprend le travail le plus récent.
6. Dans Collected artifacts, la liste affiche les artefacts de tous les participants si Participant filter est sur All participants. Cliquer sur un nom ou utiliser le filtre pour ouvrir uniquement ses artefacts et son historique des tentatives. Show all participants rétablit la liste globale, sans modifier Action targets. La liste est paginée à 50 artefacts, du plus récent au plus ancien ; Refresh list actualise les données stockées, sans collecte. Chaque ligne propose Download et Delete (confirmation et protections des preuves d’évaluation inchangées). Collection history, Correction release history et Document delivery history restent repliables ; Files est replié par défaut.

Collect workspace inclut les sous-dossiers exercises, projects, exchange, livrable et /opt/ressources, pas les corrections privées de l'hôte. Les dossiers vides peuvent légitimement apparaître. Le nombre de fichiers doit correspondre au conteneur cible. Collecte fichier/répertoire possible sur RUNNING/STOPPED ; ne pas destroy avant collecte. Collecte Juice Shop exige RUNNING.

## 7. Envoi de documents

Sélectionner les participants RUNNING dans Learning → Artifacts → Documents & corrections. Dans Send documents, choisir les fichiers ou les déposer dans la zone, puis Send selected documents. Le fichier est déposé directement dans /home/student/workspace/exchange, sans dossier delivery-* pour la version actuelle. Limites : 20 fichiers, 50 Mio chacun, 100 Mio par envoi. Un nom déjà présent n'est pas écrasé : renommer avant de renvoyer. Contrôler l'état par participant et Document delivery history. Le statut delivered ne signifie pas que le participant a lu le fichier.

## 8. Publication de corrigés

Placer le corrigé de référence dans labs/<ID>/correction sur l'hôte. Il n'est pas monté dans le conteneur avant publication. Dans Learning → Artifacts → Documents & corrections, choisir le lab, les participants et les fichiers dans Reference corrections → Release selected corrections → confirmer la diffusion. Contrôler Correction release history. Le participant trouve les fichiers publiés dans /opt/correction ; la diffusion est irréversible du point de vue pédagogique (il peut les copier). Ne jamais inclure les corrigés privés dans ressources, qui sont visibles dès le démarrage.

## 9. Suivi Juice Shop

1. Laisser les sessions APPSEC RUNNING. Dans Learning choisir groupe et lab.
2. Evaluation (All participants) : cocher le(s) participant(s) dans Action targets puis Collect Juice Shop (selected). Il est également possible de collecter l'exercice APPSEC-JUICE-ASSIGNED dans Artifacts → Collected artifacts.
3. Pour un participant précis, sélectionner Participant detail dans Evaluation puis l’onglet Juice Shop. Collect Juice Shop est limité à ce participant ; Show challenges / Hide challenges alterne avec un seul bouton dans cette carte. Vérifier les états et le timestamp.
4. Lire solved/available, ainsi que missing, disabled et unknown. Ce sont des observations, pas un score sur 20.
5. Si definition_changed, reconfigurer si nécessaire puis recollecter. Si catalogue incomplet, rafraîchir la référence et vérifier la version Docker.
6. Progress → Challenge progress → Download progress JSON si besoin hors ligne. Le participant peut actualiser sa progression directement sur son instance RUNNING. Cette lecture ne crée pas de tentative ni d'artefact ; la collecte formateur reste nécessaire pour enregistrer une observation officielle.

Aucun WebGoat Collect actif dans cette version ; les applications WebGoat/WebWolf restent disponibles. L'historique ancien n'est pas effacé. La progression n'est pas une note. Le moteur d'évaluation ci-dessous utilise la même source, mais effectue sa propre collecte officielle.

### 9.1 Définir les règles de notation

1. Dans Lab catalog, ouvrir GHDE-APPSEC-001, onglet Evaluation. Le barème par défaut est la difficulté (1 à 6 points), avec un seuil de 70 %. Choisir Equal, Weighted difficulty ou Custom. En Custom, associer un poids entier positif à chaque niveau. Le seuil peut être désactivé.
2. Dans Groups, vérifier les objectifs affectés à chaque participant. Assign evaluators permet de sélectionner les instances puis Configure rules permet une règle spécifique à cette affectation. Dans Learning, utiliser Configure evaluation dans la carte de l’évaluateur concerné ; Configure challenges ne change que l’affectation des objectifs. Reset revient aux règles héritées du catalogue. Les personnalisations n'écrasent pas le YAML.
3. En mode accompagné, les règles peuvent évoluer à chaud. En mode autonome, enregistrer une règle individuelle explicite avant le provisionnement (bloquée après NEW) ; le workflow commercial automatisé n'est pas livré.

### 9.2 Calculer et publier

1. Dans Learning, sélectionner le groupe et le lab APPSEC. Dans Evaluation, choisir les participants et Evaluate selected ou Evaluate sur la ligne individuelle. La session doit être RUNNING pour une collecte récente.
2. Le service collecte puis calcule un brouillon ; une collecte échouée donne un résultat indisponible, pas zéro. Les challenges manquants (missing) ou inconnus (unknown) bloquent la note. Les challenges désactivés (disabled) sont exclus du barème dans tous les modes ; un barème vide ne donne aucune note.
3. Results ouvre le participant ; déplier Evaluation history dans la carte Juice Shop puis View details pour consulter le résultat, ses points, le seuil, les critères et la preuve. Saisir éventuellement un retour et cliquer Publish partial result pendant la formation, ou Validate final result lors de la clôture.
4. Si la note est validée pour la clôture, cliquer Publish final result et confirmer. Une publication partielle confirmée ou une publication finale rend la note et le feedback visibles dans Mon évaluation. La progression directe reste indépendante.
5. Pour changer le barème ou reprendre une collecte, relancer Evaluate, puis valider et publier la nouvelle version. Une version publiée antérieure reste conservée et visible dans l’historique du participant ; une preuve devenue obsolète ou une règle modifiée exige une nouvelle évaluation avant publication. La publication en lot n'est pas encore disponible.

Exemple : difficulté 1 résolue, difficulté 2 non résolue : 1/3 points = 33,33 %. Un résultat complet peut être exactement 0 %. Un résultat absent est affiché sans note.

### 9.3 Noter manuellement

1. Dans Lab catalog, ouvrir GHDE-OT-001 → Evaluation → Configure evaluation. La grille d'exemple comporte quatre critères totalisant 100 points, seuil 70 %. Modifier Evaluation title, critères, maxima et seuil selon le TP. Import/export rubric JSON permet de réutiliser une grille ; l'import ne l'applique qu'après Save evaluation rules.
2. Dans Groups → participant → Assign evaluators → Configure rules (ou Learning), personnaliser sa grille si nécessaire. Use lab defaults revient à l'héritage du catalogue. Le champ Evaluation title change le titre de l'instance sans en changer l’identifiant. Les titres historiques sont conservés ; après changement de règles, les anciens brouillons restent consultables mais doivent être évalués de nouveau pour être publiés.
3. Dans Learning, choisir le groupe et le lab, collecter si nécessaire les travaux par Collect workspace. La session peut ensuite être arrêtée ou détruite, sans retirer l'affectation.
4. Dans Evaluation, cliquer Grade manually sur un participant. Cocher **Criterion assessed** uniquement pour les critères réellement évalués, saisir les points (deux décimales au plus), les commentaires et, facultativement, sélectionner les artefacts correspondants. Décoché signifie non évalué ; coché avec zéro signifie évalué à zéro. Une case cochée exige des points. Le compteur de progression affiche les critères traités ; la note reste provisoire jusqu’à publication finale, même si la grille est complète. Save draft conserve une version ; Edit draft crée la révision suivante.
5. Dans la carte de l'évaluateur manuel (ou Evaluation history → View details), cliquer Publish partial result pour une note intermédiaire, même si tous les critères sont notés. À la clôture, utiliser Validate final result, puis Publish final result. Seuls les résultats publiés apparaissent au participant.
6. Les modifications de grilles ou de brouillon n'écrasent pas les évaluations précédentes. Les artefacts associés à une évaluation ne peuvent pas être supprimés. Une preuve n'est pas obligatoire : le formateur peut noter un travail évalué hors ligne.

### 9.4 Affecter plusieurs évaluateurs

Dans APPSEC, Juice Shop est sélectionné par défaut pour conserver le comportement des anciennes sessions. L’évaluateur Manual evaluation est disponible mais non sélectionné par défaut. Dans Group & participants, développer un participant puis Assign evaluators. Cocher les instances souhaitées (ou toutes les décocher), puis Save selection. Configure rules ouvre les paramètres d'une instance. Le bouton Select lab defaults remet les cases à la valeur actuelle du YAML ; enregistrer la sélection.

Dans Learning, le sélecteur Evaluator permet de choisir l'instance du tableau. Le détail du participant affiche simultanément toutes les cartes d'évaluation, y compris les instances historiques, avec leur propre historique. Les raccourcis Jump to evaluator permettent d'accéder à une carte sans masquer les autres. Le nombre d'évaluateurs attribués est affiché en tête de section. Noter manuellement le travail même si la session est arrêtée, à condition que l'affectation soit active. Valider et publier chaque résultat séparément. Les notes anciennes restent visibles si l'instance est retirée ; les anciens brouillons de cette instance ne sont plus validables. Une réaffectation nécessite un nouveau brouillon. Une autre instance n'est pas impactée.

En mode autonome, la sélection et les règles doivent être préparées avant provisionnement et restent verrouillées après NEW. Un formateur peut toutefois noter une instance manuelle déjà sélectionnée et configurée. La note composite est disponible ; aucun connecteur Moodle n'est livré. Une archive pédagogique contient les résultats indépendants et leurs preuves, mais ne reconfigure pas automatiquement les sélections ou les règles actives ; pour sauvegarder ces configurations, sauvegarder SQLite et les manifestes.

### 9.5 Archiver ou supprimer

Dans Learning, sélectionner le groupe, le lab et cocher les participants. Dans **Archives → Learning archive**, choisir les catégories : Participant workspace, Lab resources, Reference corrections, Complete evaluation history et Collected artifacts. Cliquer **Export selected participants**, extraire le ZIP, puis ouvrir `index.html` dans un navigateur. Aucun serveur n’est nécessaire.

- Workspace et ressources : dernière capture complète enregistrée, et non le système de fichiers en direct. Collect workspace permet d’actualiser la capture avant l’export. Une capture indisponible ou partielle provoque un message d’erreur ; ne pas substituer silencieusement une ancienne capture. Les ressources d’archives sources strictement identiques sont stockées une seule fois.
- Corrections : fichiers de référence actuellement présents dans le lab, privés côté formateur ; il ne s’agit pas d’une reconstitution des anciennes publications.
- Évaluations : toutes les versions des évaluateurs, même désaffectés, critères, seuils, points, commentaires, preuves, transitions et dates. Le rapport du groupe distingue dernière version et dernière publication. Le rapport intègre également la synthèse composite à la date d’export.
- Le HTML permet de consulter les versions dépliables et la progression. Les CSV (UTF-8 BOM, séparateur point-virgule) s’ouvrent dans un tableur et distinguent résultats et critères ; le JSON conserve le contexte complet. Les liens vers les preuves sont disponibles lorsque la catégorie Collected artifacts est sélectionnée.
- Le dossier est privé, car il peut contenir des brouillons, des corrigés non publiés et des travaux d’apprenants. Ne pas le transmettre intégralement aux participants. Les fichiers collectés restent non fiables et ne sont jamais exécutés par le rapport.
- En cas d’artefact manquant ou corrompu, l’export des catégories concernées est refusé avec un message. Sélectionner uniquement Complete evaluation history permet d’archiver les évaluations indépendamment des blobs.

**Technical backup / restore** est une section repliable séparée : Export restoration ZIP exporte la sauvegarde technique V1 compatible avec les versions précédentes ; Import backup la restaure dans les mêmes sessions existantes, sans écrasement ni doublon. Le ZIP pédagogique lisible n’est pas un format de restauration. Export evaluation history (JSON) reste également disponible. N’importer que des sauvegardes de confiance. Ces fonctions ne constituent pas une sauvegarde intégrale du runtime ni un transfert automatique vers de nouvelles sessions.

Les sections Workspace files, Collected artifacts et Recent operations sont initialement repliées ; cliquer sur le titre pour les ouvrir, comme Collection history.

Dans Collected artifacts, Delete supprime un artefact après confirmation et
journalise l’opération. Les preuves liées aux évaluations sont protégées.

## 10. Messagerie pédagogique

Dans Groups & participants → Messagerie pédagogique, activer/désactiver la messagerie et les canaux privé/groupe, puis Enregistrer. Par défaut les deux canaux sont permis. Dans Messages, choisir groupe et conversation : discussion commune ou privé avec un participant. Écrire, envoyer ; les non-lus affichent un badge rouge. Le participant dispose d'un Chat flottant.

Messages texte jusqu'à 2 000 caractères, rafraîchissement périodique d'environ 5 s, historique paginé, limitation de débit. Le chat reste disponible indépendamment du conteneur si l'accès participant est valide. Pas de pièces jointes dans chat : utiliser Send documents. Les messages sont persistés sur l'hôte ; pas de chiffrement applicatif du texte ni de fonctions de modération/effacement avancées.

## 11. Fin de formation et retrait

Collecter et vérifier chaque participant, exporter workspace et progression, publier les feedbacks si prévu, révoquer les invitations, détruire les environnements. Remove lab est utilisable après destruction des ressources et permet un retrait restaurable. Remove participant / Delete group exigent que les sessions soient détruites ; les historiques existants peuvent être archivés. Ne pas confondre suppression logique et purge de données. Voir [maintenance](MAINTENANCE.md).

## Progression par évaluateur et globale

Dans **Learning**, choisir le groupe et le lab. La section **Composite tracked progress** affiche chaque évaluateur affecté, son indicateur de suivi, son poids et la progression globale. La même synthèse figure dans le détail du participant.

- Juice Shop : challenges résolus / disponibles dans le dernier relevé valide. Collect Juice Shop ou Evaluate actualise le relevé enregistré. Les challenges désactivés sont exclus. Les objectifs introuvables/non vérifiés signalent un relevé partiel.
- Manuel : critères évalués / critères attendus (un critère noté zéro est évalué). Une grille sans brouillon débute à 0 %. Un changement de contexte rend l'ancien brouillon non applicable au calcul.
- **Configure weights** : saisir des poids entiers relatifs de 0 à 1000. Un poids zéro exclut cet évaluateur de l'agrégat tout en conservant sa progression individuelle. Les poids ne modifient jamais la notation. **Equal weights** rétablit l'égalité ; après une modification de la sélection, les poids repartent à égalité.
- Si une mesure pondérée manque, la progression globale reste indéterminée ; si un relevé est partiel, la progression affichée reste signalée comme partielle.

Le portail actualise les mesures Juice Shop par le mécanisme direct existant, sans enregistrement officiel. Le suivi manuel ne divulgue ni note ni commentaires avant publication. Dans Learning archive, cocher **Evaluations** pour inclure la synthèse de progression dans le rapport HTML et dans `evaluations/progress.json`. L'archive représente l'instant de l'export, pas une série temporelle de progression.

## Publier une évaluation manuelle partielle (05.3.5.7.3)

Dans Learning, utiliser la carte de l’évaluateur manuel. Si au moins un critère est évalué, la note provisoire apparaît avec **Publish partial result**. **Evaluation history** permet de consulter les détails en lecture seule. Depuis 05.3.6.2, le bouton reste disponible même lorsque tous les critères sont évalués. Renseigner un feedback général facultatif, cliquer et confirmer. La publication ne détermine ni réussite ni note finale et ne modifie pas les points existants. Un brouillon actuel enregistré avec la version précédente peut être publié via ce bouton sans être recréé.

**Continue evaluation** reprend ensuite une publication partielle actuelle (hors archive importée) : points, états, commentaires et références d'artefacts. Sauvegarder produit toujours un nouveau brouillon distinct. Les anciennes publications restent consultables. Pour retirer un critère de l'affectation, ouvrir **Configure evaluation** au niveau du participant et enregistrer la grille modifiée. Le nouveau contexte requiert une nouvelle saisie des notes ; les anciennes publications conservent leur barème initial. Un critère de la grille simplement non évalué demeure en attente.

Exemple : deux critères à 25/30 et 30/40, troisième à 30 points en attente. Progression : 2/3 (66,67 %), note provisoire : 55/100 (55 %). Les 30 points du critère en attente restent au dénominateur, mais aucune note zéro n’est enregistrée pour ce critère. Le participant voit les trois critères et leurs états. Si le troisième est retiré de la configuration du participant, ressaisir les deux notes dans la nouvelle grille : progression 2/2 (100 %), note finale 78,57 %. S'il reste affecté et est évalué à zéro, le maximum reste 100 et la note finale est 55 %. Valider puis cliquer **Publish final result**.

Les archives distinguent les scores provisoires et définitifs. Le calcul du provisoire utilise le barème complet de la révision enregistrée, y compris pour les publications partielles déjà existantes ; leurs points saisis et les notes finales ne changent pas. La remontée Moodle n'est pas encore implémentée ; seuls les résultats finaux publiés seront éligibles.

## Organisation des évaluateurs (05.3.5.8)

Dans Participant history, le bloc **Composite tracked progress** précède **Evaluation**. Chaque carte d’évaluateur contient ses actions et son historique propre. Juice Shop présente les objectifs affectés, la collecte et son détail, le dernier brouillon et le résultat publié ; une grille manuelle présente la progression des critères et les commandes de notation. Les résultats restent distincts de la progression.

Les historiques sont repliés par défaut et s’ouvrent automatiquement sur un brouillon enregistré ou un résultat en cours de validation/publication. **Load older results (all evaluators)** charge la page suivante du participant et répartit les résultats dans les bonnes cartes, y compris les évaluateurs retirés du catalogue. Ce bouton n’apparaît que lorsqu’une page suivante existe. L’absence de résultat dans une page partielle ne signifie pas l’absence d’historique.

Les actions de groupe restent dans Pedagogical progress et Evaluation. Si l’évaluation est indisponible, la collecte et la configuration des objectifs restent accessibles dans une carte Juice Shop dédiée. Les restrictions d’une affectation verrouillée ou retirée restent applicables.

## Évaluation composite (05.3.6)

Dans Learning, sélectionner le groupe et le lab, puis consulter **Composite grade — lab grade** dans l'historique du participant. La synthèse du groupe permet aussi de sélectionner un participant. Affecter d'abord les évaluateurs via **Assign evaluators**. Utiliser **Configure grade weights** pour définir les poids relatifs entiers de 0 à 1000 ; au moins un poids doit être positif. Par défaut ils sont égaux. Le poids 0 exclut seulement l'évaluateur du calcul global, sans retirer son affectation ni son historique. Les poids de progression restent indépendants. Sauvegarder la configuration des poids et publier les évaluations selon leurs workflows habituels : la note composite est recalculée, sans bouton distinct de publication globale.

| Juice Shop (60 %) | Manuel (40 %) | Note globale |
|---|---|---|
| En attente | En attente | En attente, sans note |
| 80 % définitif | En attente | 48 % provisoire |
| 80 % définitif | 10 % provisoire | 52 % provisoire |
| 80 % définitif | 70 % définitif | 76 % définitif |

Le calcul utilise les points acquis sur le barème publié complet, pondérés par les poids totaux affectés, et arrondit le résultat global à deux décimales. Une note de zéro réellement publiée est valide ; l'absence de note reste un état en attente. Un nouveau brouillon ne remplace jamais une publication. Un ancien résultat devenu incompatible avec les objectifs ou le barème actuels ne contribue plus au total : publier une nouvelle évaluation. Une modification de la sélection d'évaluateurs rétablit les poids égaux ; reconfigurer si nécessaire. Pour un parcours autonome, les poids sont verrouillés comme les affectations après l'état NEW.

Changer les poids recalcule immédiatement le total visible dans le portail, sans réécrire les publications individuelles. Le total est une projection actuelle, non une nouvelle publication immuable ; les exports pédagogiques conservent un instantané. Le ZIP pédagogique contient, si les évaluations sont sélectionnées, le rapport HTML, le fichier par participant `evaluations/composite-grade.json` et `group-composite-grades.csv`. Le backup technique conserve les révisions de poids en V2. Aucun seuil global de réussite ni synchronisation Moodle pour le moment.

## Finalisation de Juice Shop (05.3.6.1)

Dans la carte de l'évaluateur Juice Shop, lancer **Evaluate** pour calculer une nouvelle note à partir de la mesure officielle. Tant que la formation se poursuit, choisir **Publish partial result** et confirmer ; le feedback est facultatif. Le participant voit la note provisoire et les challenges résolus/non résolus. Le calcul du score reste identique : seuls les défis éligibles entrent dans le barème, les non résolus comptent zéro et les objectifs manquants/inconnus empêchent un score vérifiable. À la prochaine publication, refaire Evaluate pour créer une nouvelle version ; aucun ancien résultat n'est écrasé.

À la fin de la formation, lancer une dernière évaluation, cliquer **Validate final result**, confirmer la clôture pédagogique, puis **Publish final result**. Il n'est pas nécessaire que le participant ait résolu tous les challenges, et une note de 100 % ne déclenche pas automatiquement la finalisation. Ces actions et le champ Feedback sont disponibles uniquement dans la carte de l’évaluateur ; l’historique est en lecture seule. Éviter de refaire une collecte entre la validation et la publication : une nouvelle preuve peut rendre le résultat obsolète.

Les publications automatiques intermédiaires ne déterminent pas de réussite/échec. La note composite ne devient définitive qu'après publication finale des évaluateurs requis. Une note finale publiée dans une version antérieure reste définitive ; si la formation est encore en cours, publier un nouvel instantané partiel. Les anciens résultats restent historiques. Les archives lisibles distinguent les types de publication, et les backups techniques contenant des publications automatiques intermédiaires utilisent V3. Le formateur conserve la maîtrise de la finalisation ; la politique participant/automatique du mode commercial reste à définir.

## Publier une grille entièrement évaluée sans clôturer (05.3.6.2)

Dans Learning, utiliser **Grade manually** ou **Continue evaluation**, remplir tous les critères et enregistrer avec **Save draft**. Dans la carte de l'évaluateur, deux choix sont possibles : **Publish partial result** permet d'envoyer la note et les commentaires au participant pour révision de son travail ; **Validate final result** prépare la clôture, puis **Publish final result** publie la note définitive. Les détails du dernier résultat restent consultables dans l’historique, sans commandes de publication dupliquées. Une publication provisoire peut avoir n'importe quel score de 0 à 100 %, même avec 100 % de critères évalués.

Après remise améliorée, **Continue evaluation** préremplit la dernière grille provisoire applicable. Modifier les points, commentaires et preuves pertinents, sauvegarder puis republier provisoirement ou finaliser. Chaque sauvegarde crée une nouvelle version ; aucun ancien score n'est écrasé et aucune nouvelle note privée ne modifie celle affichée au participant. Le composite reste provisoire tant qu'un évaluateur requis est provisoire. La finalisation commerciale et Moodle ne sont pas modifiés.


## Traiter les demandes d’évaluation (05.3.6.3)

Le badge rouge **Learning** indique les demandes ouvertes de tous les groupes. La file **Evaluation requests** se rafraîchit périodiquement et possède un bouton de rafraîchissement. Les demandes contiennent l’évaluateur, les critères, le commentaire éventuel et un lien **Download submitted workspace** si une capture a été remise. **Open evaluation** ouvre le participant et la grille, marque la demande en cours de correction, indique les critères demandés et présélectionne la capture pour ces critères (dans la limite des références autorisées). Ajuster les points et les preuves, sauvegarder le brouillon, publier un résultat partiel ou final dans le panneau Evaluation.

**Complete request** devient disponible lorsque la dernière nouvelle publication du même évaluateur et du même contexte couvre tous les critères de la demande. Le bloc **Evaluation request** est également rattaché à la carte de l’évaluateur manuel concerné, juste après les commandes de publication. Les critères demandés, le commentaire, la capture éventuelle et le bouton **Complete request** y sont accessibles. Le bouton de notation de cette carte conserve le contexte de la demande. Après la sauvegarde du brouillon ou la publication, la vue revient à cette carte ; cliquer sur **Complete request** et confirmer sans remonter à la file globale. La demande est traitée sans clôturer une évaluation partielle. **Cancel request** exige un motif visible du participant. Si la grille ou l'affectation a changé, annuler l’ancienne demande et inviter à la recréer. Les historiques sont conservés dans le détail du participant et le dossier pédagogique (section évaluations). La capture remise est protégée contre la suppression.
