## Sprint 05.4.2.14.4 — Activité pédagogique Coding Challenges
- Activité APPSEC-TP03 dans le catalogue pédagogique, conditionnée à l'affectation de l'évaluateur.
- Visibilité conditionnelle générique dans le schéma et l'éditeur d'activités.
- Extension additive des parcours personnalisés, sans réinitialisation ni écrasement des activités précédentes.
- Aucun changement des notes ou images Docker.

## Sprint 05.4.2.14.3 — Publication provisoire et progression pondérée Coding
- Publication provisoire via le contrat commun pour un résultat Coding complet et vérifié, historique préservé.
- Intégration dans le moteur de progression et son interface de pondération ; lecture des observations existantes avec contrôle du contexte.
- Compatibilité des pondérations existantes mutualisée pour les deux composites ; mode autonome inchangé.
- Rendu participant des étapes bloquées et des étapes réussies pour les notes provisoires.

## Sprint 05.4.2.14.2 — Note composite Coding Challenges
- Coding participe à la note globale et à la configuration commune des poids en mode formateur, dès affectation.
- Poids égaux par défaut ; conservation des pondérations personnalisées existantes avec poids initial nul des nouveaux évaluateurs intégrés.
- Projection commune des conditions de validation/publication, y compris pour Coding.
- Aucun changement de progression composite, de mode autonome, de schéma ou d'image Docker.

## Sprint 05.4.2.14.1 — Portail : consultation des Coding Challenges avant publication
- Contenu attribué accessible au participant indépendamment des notes, états du relevé courant ou inconnus, difficultés effectives.
- Aucun changement du verrou de validation de la notation ni des poids composites.
- Tests de projection participant, isolation, interface et régression.

## Sprint 05.4.2.14 — Intégration Coding Challenges (inclut 05.4.2.15)
- Contrat commun Dashboard : consultation, collecte JSON, configuration par catalogue et exceptions, évaluation et publication manuelle après revue locale.
- Réintégration de l'affectation automatique atomique des challenges disponibles à la première activation.
- Portail : carte d'évaluation, export JSON de la dernière collecte individuelle, suivi Find It/Fix It ; suivi individuel et collectif séparé des pondérations composites existantes.
- Revue locale de la correspondance états/UI par version et image Docker, fermée par défaut ; contrôle du snapshot de configuration et refus des états incohérents.
- Aucun changement de schéma SQLite, d'image Docker ou de politique commerciale. La recette visuelle sur le runtime réel reste à effectuer par le formateur.

## Sprint 05.4.2.13.2 — Affectation initiale automatique des Coding Challenges
- Première activation sur règle YAML vierge : découverte en lecture seule du catalogue du participant ; affectation de tous les objectifs disponibles, exclusion des désactivés, refus des disponibilités inconnues.
- Révision individuelle et activation enregistrées atomiquement, avec vérification des jetons après découverte. Aucun écrasement des personnalisations ni des listes explicitement vides.
- Difficultés communes 3/6 et 4/6, pondération 40/60 inchangées ; exceptions possibles. Aucun changement des notes, du mode autonome, des images Docker ou du schéma SQLite.
- Tests de découverte, isolation, concurrence, activation CLI et non-régression. La notation réelle reste verrouillée.

## Sprint 05.4.2.13 — Affectation et barème Coding Challenges (prévisualisation)
- Évaluateur optionnel indépendant, configuration versionnée par participant (difficultés 1–6 distinctes et pondération d'étapes 40/60 modifiable).
- Collecte des seuls objectifs affectés, séparée de la découverte et liée au snapshot de configuration.
- Calcul de référence sur données synthétiques, exclusion des désactivés et maintien des bloqués au dénominateur ; états manquants/inconnus sans note.
- Blocage des notes réelles, de la publication et du mode autonome avant confirmation des états ; exclusion de la prévisualisation des composites et préservation des poids historiques.
- CLI formateur et tests ; pas de nouvelle interface spécialisée, de migration ni d'image Docker.

## Sprint 05.4.2.12 — Collecte et observations Coding Challenges
- Collecte locale distincte, individuelle ou collective ; normalisation des deux étapes selon une correspondance de référence limitée à 20.2.0, validation visuelle encore requise.
- Tentatives non notées séparées, historique et export JSON vérifié, isolation des sessions et erreurs explicites.
- Pas de modification des évaluateurs actifs, du barème, des politiques, du Dashboard, du portail ou de Docker ; pas de migration.
- Recette réelle avant toute activation de la notation.

## Sprint 05.4.2.11.1 — Correction de découverte Juice Shop 20.2.0
- Remplacement de l'ancienne lecture qui renvoyait du HTML par la métadonnée explicite du catalogue JSON déjà collecté.
- Deux lectures de métadonnées contrôlées, codes bruts isolés de la notation, contrat de diagnostic v2 et refus des schémas incompatibles.
- Test de normalisation sur le relevé réel fourni (116 classiques, 35 Coding Challenges), tests simulés des erreurs et de l'isolation.
- Aucun nouveau Docker, aucune migration, aucune modification des autres évaluateurs. Recette Windows et validation de la sémantique des états en attente.

## Sprint 05.4.2.11 — Socle technique et découverte des Coding Challenges
- Commande locale de diagnostic en lecture seule sur une session APPSEC active : version applicative, identité du runtime, catalogue dynamique des clés des Coding Challenges.
- Normalisation stricte et séparation de la difficulté classique et des futures difficultés GHDE Find It / Fix It.
- Aucune affectation, collecte de réussite, notation, activation du registre, modification du Dashboard ou du portail, migration ou reconstruction Docker.
- Tests avec métadonnées simulées ; recette de compatibilité réelle à effectuer sur Docker Desktop.
- Mise à jour d’une assertion de non-régression héritée, pour vérifier le retrait du panneau technique 05.4.2.10.2 et la conservation des actions de collecte (sans changement du Dashboard).

## Sprint 05.4.2.10.2 — Séparation du suivi pédagogique et des observations techniques
- Suppression du bloc « Observations techniques — Juice Shop » dans Dashboard → Suivi pédagogique → Suivi de la progression, y compris le résumé technique et le tableau challenge par participant.
- Conservation des cartes de progression génériques par évaluateur, des indicateurs agrégés et du détail par participant.
- Conservation des actions de collecte du formateur dans l'onglet Évaluation ; seul l'affichage redondant dans Progression est retiré.
- Aucun changement d'API, de service métier, de collecte, de notation, de schéma ou d'image Docker.
- Tests de non-régression de la vue Progression et de la conservation des actions de collecte.

## Sprint 05.4.2.10.1 — Ajustements ergonomiques du portail participant
- Demandes d’évaluation : panneau natif repliable par évaluation, fermé par défaut ; le compteur de demandes reste visible dans son intitulé.
- Progression participant : suppression du détail challenge par challenge Juice Shop ; conservation des indicateurs agrégés par évaluateur.
- Aucun changement d’API, de collecte, de moteur de notation, de données, de Docker ou du Dashboard.
- Tests de non-régression du panneau repliable et de l’absence de liste de challenges dans Progression.

## Sprint 05.4.2.10 — Demandes d’évaluation dans les cartes du participant
- Déplacement du formulaire, des demandes ouvertes et des historiques dans chaque carte d'évaluation, y compris avant la première publication.
- Rattachement par identifiant d'évaluation, conservation des demandes historiques d'évaluations retirées, même sans résultat.
- Réutilisation du contrôleur et de l'API existants, sans extension des droits : seules les évaluations manuelles encadrées éligibles permettent une demande.
- Conservation du commentaire, de la sélection des critères, de la capture optionnelle, de l'annulation et de la réponse du formateur.
- Actualisation commune des résultats et des demandes, garde de session contre les réponses tardives, interface bilingue.
- Aucun changement de service métier, de base de données, de Docker ou du Dashboard des demandes.

## Sprint 05.4.2.9 — Progression commune par évaluateur
- Vue groupe et détail par participant pour chaque évaluation affectée, notamment Juice Shop et Reporting.
- Réutilisation des projections individuelles existantes ; agrégation des compteurs connus par identifiant d’évaluation, indépendante des notes et des poids.
- Distinction des évaluations non affectées, des mesures indisponibles et des critères non encore évalués ; sessions retirées exclues de la synthèse active.
- Conservation de la progression composite et des détails techniques Juice Shop. Aucun changement de schéma, de collecte, de publication ou d'image Docker.
- Catalogue français/anglais et tests de la projection, du point d'accès Dashboard et de l’interface.

## Sprint 05.4.2.8 — Consultation des évaluateurs dans le catalogue
- Catalogue / détail laboratoire : affichage en lecture seule des évaluateurs disponibles et de leur caractère activé par défaut ou optionnel.
- Suppression des actions de configuration des évaluateurs depuis le détail laboratoire.
- L'affectation et la configuration individuelles restent dans Participants → Learning.
- Aucun changement du moteur d'évaluation, du modèle de données ou des images Docker.

## Sprint 05.4.2.7.1 — Correctif exports des corrigés et export complet

- Corrige le refus des dates de fichier antérieures à 1980 (corrigés publiés via TAR avec mtime 1970).
- Mutualise le parcours et l’écriture ZIP bornés des trois espaces ; conserve les dossiers vides et une limite commune.
- Diagnostics par espace, sans noms ni chemins de fichier dans les journaux ; messages de refus FR/EN.
- Aucun changement de schéma, des destinations de publication, de Dockerfile ou des règles d'accès.

## Sprint 05.4.2.7 — Exports participant étendus
- Réorganisation de l'onglet « Mes fichiers » : import/export du workspace côte à côte.
- Ajout des exports ZIP des ressources autorisées, des corrigés publiés et de l'export complet.
- Image workstation enrichie avec `tar`, `zip` et `unzip` pour les manipulations d'archives depuis le terminal participant.

# Changelog

## Sprint 05.4.2.6 — Publication des corrigés à la demande

- Sélection locale et glisser-déposer des corrigés dans le Dashboard, sans dépôt préalable dans le laboratoire.
- Formulaire et protocole de transfert communs avec l'envoi de documents ; publication explicite vers /opt/correction, historique et contrôle des destinataires conservés.
- Dossier serveur de référence facultatif ; API et CLI historiques conservées. Les archives de référence ne conservent pas les octets des corrigés envoyés à la demande.
- Aucun changement des images, du runtime participant ou du schéma de données ; catalogue FR/EN actualisé.

## Sprint 05.4.2.5 — Internationalisation des interfaces (05.4.2.5.1 à 05.4.2.5.4)

- Catalogue bilingue partagé par Jinja et JavaScript ; français par défaut et anglais sélectionnable depuis chaque interface.
- Préférences navigateur séparées pour le Dashboard et chacune des sessions participant ; aucune migration de données.
- Navigation, libellés des actions, formulaires, confirmations, statuts présentés et erreurs connues des transferts traduits ; les identifiants et les données métier restent inchangés.
- Tests du catalogue, du choix de langue, du cloisonnement de préférence et de la compatibilité des actions. Aucun changement des images, de Compose ou des workspaces.

## Sprint 05.4.2.3.3 — Restauration atomique sur Docker OverlayFS

- Cause confirmée sur Docker Desktop : échange atomique du dossier workspace hérité de l’image refusé avec EXDEV, alors qu’un dossier créé dans la couche inscriptible fonctionne.
- Le Dockerfile normal ne crée plus le workspace ; l’image offline efface le dossier hérité au build. L’entrypoint crée les dossiers au premier démarrage, sans les supprimer aux redémarrages.
- Refus explicite sans perte des données en cas d’échange impossible ; aucun fallback destructif. Test de recette de l’image sur conteneur temporaire et régression EXDEV.

## Sprint 05.4.2.3.2 — Formats ZIP et compatibilité workstation

- Export participant du contenu direct du workspace ; import des deux formats, sans double dossier ni assouplissement des validations. Le dossier top-level workspace est réservé : export historique dans ce cas exceptionnel.
- Vérification de la version de l’API archive avant tout envoi d’un ZIP ; échec explicite sur un ancien conteneur. Aucun changement de l’évaluation, des politiques ou du schéma de données.
- Mise à jour de l’image workstation nécessaire pour l’import v2 ; export historique interne et collectes formateur inchangés.

## Sprint 05.4.2.3.1 — Correctifs transferts et données d’évaluation

- Action participant identique pour les évaluateurs actifs, JSON d’observation ou ZIP des livrables déclarés dans les activités. Lecture seule, aucune note ni tentative ajoutée.
- Prévisualisation : validation de la structure ZIP côté hôte, attente bornée du verrou de cycle de vie et diagnostics de transfert explicites ; confirmation et restauration atomique inchangées.
- Aucun changement d’image, de manifeste, de politique ni de schéma de données par rapport au sprint 05.4.2.3.

## Sprint 05.4.2.2.2 / 05.4.2.3 — Transferts du portail participant

- Parcours : retrait du bloc historique Juice Shop, sans modification des affectations ni de la progression.
- Mes fichiers : archive complète du workspace, export des ressources lisibles depuis le workstation, prévisualisation et restauration complète confirmée, limites et validations ZIP.
- Évaluation : téléchargement des livrables réellement disponibles pour chaque évaluation active liée à des activités, sans tentative, note ou publication.
- Réutilisation du périmètre authentifié du portail et de l’éditeur non-root ; service de transfert séparé. Rebuild local de l’image workstation nécessaire pour ressources et restauration.

## Sprint 05.4.2.2.1 — Présentation du portail participant

- En-tête compact, état de l’environnement dans la barre supérieure et navigation latérale avec icônes ; titres des vues distincts des cartes.
- Onglet Évaluation (Mon évaluation) à la place de Notes. Notes publiées, historique et demandes conservés.
- Aucun changement d’API, de droit, de règle d’évaluation ni de données.

## Sprint 05.4.2.2 — Navigation du portail participant

- Quatre vues indépendantes accessibles depuis une barre latérale persistante : Parcours, Applications, Progression, Notes (incluant les demandes d’évaluation).
- Sélection conservée lors de l’actualisation générale ; changement de vue sans nouvelle requête métier ni perte des saisies ; navigation réinitialisée à la déconnexion.
- Aucun changement du moteur, des droits, du workflow ni des données.

## Sprint 05.4.2.1 — Dernière observation commune (révision 3)

- Bouton Show last observation sous le résumé des résultats de chaque évaluateur. Dernière évaluation enregistrée avec critères dépliés, et collecte distincte, en lecture seule.
- Contrat de lecture commun, réutilisation du rendu de l’historique et des tentatives/artefacts existants. Aucun changement de note, collecte, publication, tables ou politique.

## Sprint 05.4.2.1 — Interface commune des évaluateurs (révision 2)

- Capacités et projection commune par session/instance ; consultation de la définition indépendante des observations et des notes.
- Collecte individuelle seule : JSON des observations pour Juice Shop, ZIP des fichiers effectivement produits pour les rubriques manuelles à partir des livrables attendus des activités liées. Aucune création de note.
- Configuration contenu/barème et bouton Evaluate identique pour tous les évaluateurs ; réutilisation de l’éditeur sécurisé du workspace, révisions d’activités et artefacts ; mode commercial préservé.
- Patch cumulatif incluant le sprint 05.4.2, tests ciblés et recette Windows.

## Sprint 05.4.2 — Politiques d’évaluation

- Nouveau manifeste facultatif evaluation-policy.yaml et politiques par session/évaluateur, révisionnées et configurables depuis Learning / Evaluation.
- Modèle distinguant demande de calcul, publication provisoire, validation finale et publication finale ; capacités explicites des évaluateurs ; mode manuel par défaut.
- Intentions automatiques configurables mais non activées. Aucun changement de calcul, collecteur, état de résultat, publication réelle ni permission du participant.
- Politiques et révisions exportées avec les évaluations dans le dossier pédagogique ; documentation complémentaire et test de recette.

## Sprint 05.4.1 — Description pédagogique

- Catalogue facultatif pedagogy.yaml, activités, consignes, ressources et livrables ; personnalisation individuelle versionnée dans Learning / Activities et affichage participant.
- Références descriptives aux évaluations (facultatives), sans effet sur l’évaluation, les collectes, la progression ni le runtime Docker.
- Export des descriptions et révisions dans le dossier pédagogique ; table SQLite additive. Contrat détaillé et recette dans les documents du sprint.

## Sprint 05.4.0 — Consolidation conceptuelle

- Vocabulaire distinguant profils de collecte, relevés, évaluations, preuves, indicateurs de suivi et note composite ; clarifications visibles sans changement de signatures ou de données.
- Documentation d’architecture détaillée, ADR-0005, relations et flux actualisés, revue des limites et critères de validation. Manuels HTML régénérés.
- Aucun moteur, manifeste, schéma, conteneur, route ou calcul modifié. Description pédagogique et Moodle non implémentés ; point d’arrêt pour validation du concepteur.

## Sprint 05.3.6.4.2 — Liste globale des artefacts

- Learning / Artifacts / Collected artifacts : affichage immédiat des artefacts du groupe et du lab, sans sélection obligatoire d’un participant. Filtre partagé, identité sur chaque ligne et pagination de 50 entrées ; historique des tentatives conservé pour le participant consulté.
- Nouvel endpoint privé de lecture des métadonnées, chargé à la demande. Les cibles d’action restent indépendantes du filtre ; téléchargements, suppression et protection des preuves utilisent les commandes existantes. Aucune migration ou modification de conteneur.

## Sprint 05.3.6.4.1 — Visibilité des évaluateurs

- Learning / Evaluation : toutes les cartes d’évaluation sont visibles en même temps, y compris une évaluation manuelle sans résultat. Les boutons d’accès direct font défiler la page sans masquer les autres cartes.
- Compteur des évaluateurs attribués et message explicite si leur chargement échoue. Règles de notation, publication, historique et demandes inchangés.

## Sprint 05.3.6.4 — Réorganisation Learning

- Navigation latérale en cinq vues : demandes, progression, évaluation, artefacts et archives. Contexte partagé et cibles collectives indépendantes ; aucune modification des API ou du moteur de notation.
- Onglets par évaluateur et par type d’artefact, accès direct depuis une demande et filtres de file. Les anciens boutons, opérations, garde-fous et historiques restent disponibles.
- Documentation formateur et tests de navigation actualisés. Aucune migration, image Docker ou donnée modifiée.

## Sprint 05.3.6.3.2 — Demande attachée à l’évaluateur

- Learning : affichage de la demande active sous les commandes de publication de l’évaluateur manuel concerné ; retour à la carte après sauvegarde, validation ou publication. Clôture et annulation directement dans cette carte.
- Règles de clôture et historique inchangés ; aucune nouvelle donnée ou migration.

## Sprint 05.3.6.3.1 — Publication sans doublons

- Learning : champ Feedback et commandes de publication/validation uniquement dans la carte de chaque évaluateur. Historique consultatif avec notes, critères, preuves et commentaires sauvegardés.
- Aucun changement des règles d’évaluation, des données ou des images Docker.

## Sprint 05.3.6.3 — Demandes d’évaluation

- Portail : sélection des critères manuels, commentaire facultatif, soumission facultative d’une nouvelle capture du workspace, annulation avant prise en charge et historique.
- Learning : file globale, badge rouge des demandes ouvertes, accès direct à la grille avec critères demandés et capture jointe, clôture après une nouvelle publication couvrant les critères.
- Historique durable indépendant des notes, protection de la capture, refus des demandes en double, contrôles de session et de contexte.
- Dossier pédagogique HTML/JSON et export historique JSON enrichis ; backup V3 inchangé (sauvegarder le runtime complet pour restaurer les demandes).
- Aucun changement des images Docker ni du calcul ou des politiques de publication. Mode piloté par le formateur uniquement.

## Sprint 05.3.6.2 — Grilles manuelles complètes provisoires

- Publish partial result reste disponible lorsque tous les critères sont évalués, indépendamment du score. Les notes provisoires ne déclenchent pas de décision de réussite.
- Continue evaluation reprend les points, commentaires et références d’artefacts ; la sauvegarde et chaque publication préservent les anciennes versions.
- Les actions de publication et de validation finale sont accessibles dans la carte de l’évaluateur manuel. Le portail distingue 100 % de critères évalués et une note encore provisoire.
- Réutilisation des marqueurs de publication complète et du backup V3 ; aucun nouveau schéma SQLite, changement de calcul, Docker ou reprovisionnement.

## Sprint 05.3.6.1 — Finalisation des évaluations automatiques

- Juice Shop calcule une mesure provisoire et permet autant de publications intermédiaires que nécessaire, même à 0 % ou 100 %. La clôture explicite valide puis publie la note finale, indépendamment de la résolution complète des challenges.
- Actions et feedback accessibles directement dans la carte de l’évaluateur et dans les détails du dernier résultat.
- Marqueur de publication automatique intermédiaire immuable, sans validation finale ; les projections participant et composite n’exposent pas de note finale ou de décision pour un résultat partiel.
- Archives lisibles et backup technique V3 préservent les publications intermédiaires ; V1/V2 restent importables. Publications historiques préservées.
- Pas de nouvel acteur de finalisation automatique ou participant ; pas de dépendance Moodle, changement de calcul, rebuild Docker ou reprovisionnement.

## Sprint 05.3.6 — Évaluation composite

- Note globale du lab distincte de la progression ; pondérations versionnées par affectation de participant. Poids égaux par défaut, zéro hors note globale.
- Calcul à partir des seules publications compatibles, note provisoire sur le poids total jusqu’à publication définitive de tous les évaluateurs requis. Aucun brouillon ne contribue.
- Synthèses du groupe, détail formateur et portail participant : notes, poids et statuts par évaluateur.
- Instantané HTML/JSON/CSV dans l’archive pédagogique, export JSON historique enrichi et backup technique V2 compatible avec l’import V1.
- Table SQLite additive, aucune reconstruction Docker ni migration manuelle. Pas de connecteur Moodle, ni publication composite autonome.

## Sprint 05.3.5.8 — Cartes des évaluateurs dans Learning

- Sous Participant history, Composite progress précède Evaluation. Chaque évaluateur regroupe ses commandes, son résultat et son historique repliable.
- Juice Shop intègre Show / Hide challenges, Collect Juice Shop et Configure challenges dans sa carte, distinctement de Configure evaluation. L’affectation des objectifs utilise toujours le dialogue partagé et la vérification de révision existante.
- Progression manuelle, résultats provisoires et historique par évaluateur restent consultables ; les pages anciennes sont réparties par identifiant stable. Une seule continuation charge les résultats plus anciens de tous les évaluateurs. Les résultats d’un évaluateur historique restent accessibles.
- Les actions collectives restent disponibles. Aucun changement de modèle, d’API, de calcul, de Docker ou de base de données.

## Sprint 05.3.5.7.3 — Note provisoire représentative

- La note manuelle provisoire rapporte les points acquis au barème total affecté (10/100 = 10 %), avec les critères en attente conservés sans note. La progression et la décision finale restent distinctes.
- Le portail déplie les critères d’une publication intermédiaire et présente explicitement les états évalué/non évalué, les points et le nombre de critères évalués.
- Les historiques et archives utilisent le barème original complet pour les mesures provisoires, y compris celles des anciennes publications intermédiaires. Aucun changement des points enregistrés ni des notes finales.

## Sprint 05.3.5.7.2 — Publications intermédiaires (version simplifiée)

- Publication partielle explicite d'une grille manuelle actuelle, lorsqu'au moins un critère est évalué et un autre reste en attente. Points provisoires calculés sur les seuls critères évalués ; aucun score définitif ni décision de réussite.
- Reprise d'une publication partielle en nouveau brouillon ; historique et preuves conservés. Une grille terminée suit toujours Validate result puis Publish final result.
- La grille affectée au participant est l'unique source de vérité pour le barème et la progression. Retirer un critère uniquement via Configure evaluation crée une version de grille distincte ; aucune exclusion dans la saisie.
- Portail et archives HTML/CSV/JSON distinguent les résultats provisoires et définitifs. Sauvegarde/restauration V1 conservée, avec validation des nouvelles publications par cette version. Le futur connecteur Moodle doit sélectionner uniquement les publications finales.
- Aucune migration SQLite, modification Docker ou réaffectation nécessaire. Les anciennes grilles incomplètes peuvent être publiées partiellement si elles sont encore actuelles.

## Sprint 05.3.5.7.1 — Brouillon manuel partiel

- Case explicite `Criterion assessed` par critère : décoché = non évalué, coché = points requis (zéro accepté).
- Progression de saisie visible en nombre de critères et en pourcentage ; sauvegarde partielle et reprise de brouillon.
- Aucun changement du contrat API, du barème, de la publication ou du schéma de données.
- Les anciennes valeurs zéro restent évaluées. Décocher les critères non traités et sauvegarder une nouvelle révision pour rectifier la progression.

## Sprint 05.3.5.7 — Progression par évaluateur et composite

- Moteur de progression distinct des notes : challenges disponibles résolus et critères manuels évalués, y compris avec zéro point.
- Pondérations relatives versionnées par affectation (égalité par défaut) ; configuration verrouillée selon les règles d'affectation.
- Learning et portail participant affichent progression individuelle et globale ; le bouton d'actualisation réutilise la lecture directe existante.
- Archive pédagogique : synthèse HTML par groupe et participant, et fichier `evaluations/progress.json` par participant.
- Note composite, intégration Moodle et automatisation commerciale non livrées. Aucun changement Docker.


## Sprint 05.3.5.6 — Pedagogical Archive & Reporting

- Learning archive : sélection indépendante du workspace, des ressources, des corrections, des évaluations et des artefacts historiques.
- ZIP pédagogique organisé par participant avec index HTML autonome, historique exhaustif, progression par version, CSV (résultats et critères), JSON et métadonnées de provenance.
- Captures vérifiées, ressources partagées si les archives sources sont identiques, corrigés privés de référence à la date d’export, liens vers preuves incluses.
- Le ZIP technique V1 et son import restent accessibles séparément dans Technical backup / restore. Aucun changement de notation ni d’image Docker.

## Sprint 05.3.5.5.1 — Evaluation title, archive and collapsible sections

- Titre générique de la grille APPSEC, personnalisable dans les règles du lab ou du participant. Les résultats passés gardent leur titre.
- Raccordement effectif des boutons Export complete archive ZIP et Import archive dans Learning, avec affichage des erreurs.
- Export JSON indépendant de tout l’historique des évaluations, y compris les brouillons, transitions, barèmes et métadonnées des preuves. Ce JSON n’est pas une archive restaurable.
- Workspace files, Collected artifacts et Recent operations repliés par défaut et alignés sur Attempt history.

## Sprint 05.3.5.5 — Multi-evaluator assignments

- Manifeste V2 déclaratif, plusieurs instances avec identifiants distincts ; V1 compatible.
- APPSEC : Juice Shop conservé (actif par défaut) et rapport technique manuel (optionnel).
- Sélection individuelle révisée et persistée, y compris sélection vide ; règles indépendantes par instance.
- Learning affiche un sélecteur d'évaluateur et les cartes par participant ; le portail affiche les publications distinctes et les évaluateurs en attente.
- Désaffecter conserve les anciennes publications, invalide les brouillons non publiés et empêche le recalcul tant que désactivé.
- Le passage V1 vers V2 conserve le contexte et les barèmes existants quand l'évaluateur reste inchangé.
- Patch cumulatif incluant 05.3.5.4, sans rebuild Docker.

## Sprint 05.3.5.4 — Manual rubric evaluator

- Adaptateur enregistré `manual_rubric`, grille déclarative par lab, exemple IT/OT.
- Éditeur catalogue et affectation, seuil facultatif, import/export JSON des grilles.
- Notation individuelle sans collecteur ni Docker, commentaire par critère, preuves facultatives liées aux artefacts collectés.
- Brouillons versionnés, note en pourcentage après saisie complète, validation/publication distinctes.
- Historique participant publié et archive compatible, protection des artefacts référencés.
- Aucun changement des images, du cycle de vie ou du moteur Juice Shop.

## Sprint 05.3.5.3 — Learning archives and evaluation history

- Participant: paginated history of published evaluations, feedback and criteria.
- Trainer: versioned learning archive export/import, artifact deletion with audit and evidence protection.
- Dashboard: bordered participant sections and sticky desktop sidebar.
- Scoring v2: exclude disabled objectives in every selection; block missing/unknown and empty denominators.
- Archive imports preserve original records and do not overwrite existing data. Imported drafts are historical.


## Sprint 05.3.5.2.1 — Evaluation result validation hotfix
- Fix false stale-deployment detection for legacy Docker observations that omitted container IDs. New lifecycle observations include the ID; known container mismatch still blocks transitions.
- Open evaluation details inline below the chosen result; local loading/error/retry feedback, one show/hide control, retained expansion on validation/publication, explicit transition-block reasons.
- No database migration or image rebuild. Existing scores and evidence remain unchanged.

## Sprint 05.3.5.1–2 — Evaluation contract and Juice Shop
- Add registered evaluation adapters and versioned lab evaluation manifests, normalized 0–100% scores, optional passing threshold, immutable rule/result snapshots and separate validation/publication events.
- Juice Shop grades only officially collected assigned objectives, with equal, difficulty-weighted or custom difficulty weights. Missing evidence is not a zero; unavailable selected objectives block grading. All available mode explicitly excludes Docker-disabled objectives.
- Configure at lab catalogue and override per participant. Group/individual evaluation, detail/history, explicit validation with feedback then publication, and a separate participant read-only published-result panel.
- Additive SQLite tables; no Docker rebuild, reprovision or Moodle dependency. Manual rubric and composite evaluators remain future work; automatic code/files/configuration evaluation is excluded from current scope.

## Sprint 05.3.4.10 — Participant live progress hotfix
- Both participant refresh controls and initial portal loading query the owned running Juice Shop instance, with the current assigned challenges and an explicit observation timestamp.
- Live preview uses the existing bounded runtime adapter and normalization, a session-scoped same-origin endpoint, a shared lifecycle lock and a short per-session refresh interval. Stopped labs may show the last stored trainer observation, explicitly labelled.
- No learning attempts, artifacts, scores or catalogue updates from participant refresh. Trainer Collect Juice Shop remains the official persisted observation. No migrations, image rebuild or reprovisioning.

## Sprint 05.3.4.9 — Documentation & architecture baseline
- Windows installation scripts: separate designer and administrator/trainer bootstrap, shared checks, optional image preparation/build and documentation tools, preserved runtime and venv.
- Documentation revision 2: three separate offline manuals (architecture, administrator/trainer, participant) with independent table of contents and search, plus a shared landing page. Participant HTML is distributable alone.
- Documentation-only: current architecture, session/data/network contracts, security limits, CLI/API inventory, operator/trainer/participant/lab-design guides, maintenance and test checklist.
- Add offline HTML manual, versioned diagrams and reproducible documentation builder. No application, schema, runtime or Docker image change.

## Sprint 05.3.4.8 — Unread message badges
- Red unread counters across trainer navigation, conversations and participant chat; buttons and notification behavior unchanged. Bump shared stylesheet cache key.

## Sprint 05.3.4.7 — Pedagogical messaging
- Add group discussions, trainer/participant private conversations, persisted unread cursors, bounded paginated history, trainer Messages navigation and participant floating chat. Plain text, refreshed every five seconds.
- Per-group on/off and channel settings, enabled by default for local instructor-led use. SQLite tables are additive and keyed to group/membership, independent of Docker/learning/LMS. Archived identities cannot regain an old private conversation.
- Verify exact scoped invitation, active membership and channel permissions in the same transaction as each participant chat operation; separate private trainer routes, same-origin writes, escaped text, 2,000-character messages and per-sender rate limit. No file uploads, audio, production hardening or Moodle integration.

## Sprint 05.3.4.6 — Participant portal layout
- Place the environment above a responsive two-column layout: practical pathway then progress on the left, live application links on the right. Stack the columns on smaller screens.
- Improve personal progress cards and collapsible objectives and challenges. Preserve session-scoped access, latest-observation semantics and explicit unavailable states. No backend, Docker, dependency or data changes.

## Sprint 05.3.4.5 — Participant progress dashboard and Windows launchers
- Add read-only personal Juice Shop progress with latest stored observation, valid objective scope, solved/remaining counts, exceptions, and collapsible challenge list. Session-scoped cookie enforced before and after the read; no Docker calls, raw errors, credentials, other participants or teacher routes. No grade or Moodle yet.
- Add independent PowerShell launchers for the dashboard and participant portal. Defaults use the same local gateway profile, configurable by parameter; detect .venv and keep dashboard system-proxy support.

## Sprint 05.3.4.4 — One Show/Hide progress control
- Replace separate progress view and hide buttons with a single toggle in group and individual challenge cards and historical attempt details. Reset the previously selected group row when showing another observation. No backend changes.

## Sprint 05.3.4.3 — Collapsible correction and document histories
- Collapse Correction release history and Document delivery history by default; show record counts and retain independent per-session expansion state while navigating Learning. Existing records, errors and delivery paths remain visible on expansion.
- Collapse workspace file previews by default; add Hide challenges (Hide lessons for historical WebGoat data) to all stored progress detail views. UI-only change.

## Sprint 05.3.4.2 — Juice Shop progress only, collapsible attempts
- Retire WebGoat progress from the active learning catalogue, pedagogical dashboard and collection API/CLI (including legacy attempts); preserve WebGoat/WebWolf practice access, pinned definitions, observations and artifact downloads.
- Keep the source manifest digest and assignment schemas unchanged to preserve existing Juice Shop progress.
- Collapse Attempt history by default, with count and per-session expansion state, alongside Artifacts. No Docker rebuild, reprovision or data migration.

## Sprint 05.3.4.1 — Server-side WebGoat progress and collapsible artifacts
- Defer WebGoat lesson selection; portal users create their own account, trainer does not enter credentials. Remove authenticated catalogue and collection routes. Juice Shop scope, locking and live collection retained.
- Replace active WebGoat collection with an offline read-only HSQLDB clean checkpoint tracker adapter. Observed lessons/accounts only, no full catalogue denominator. Historical observations retained; no implicit lifecycle action. The actual 2025.3 container/schema requires validation.
- Collapse Artifacts history by default; count always visible, expansion remembered per session while navigating Learning. No Compose, image, manifest, Python dependency or SQLite schema change.

## Sprint 05.3.4 — Instructor-led pedagogical dashboard
- Shared assignment dialogue in Groups and Learning, including hot edits with optimistic revision checks and autonomous lock.
- Show assigned Juice Shop and WebGoat progress side by side for the group and individual, with separate totals, current-revision freshness, direct selected/individual provider collection and history. No combined score.
- Discover WebGoat lessons directly from an authenticated existing RUNNING reference session (menu only, no attempt, password not persisted); cache for future configuration before provisioning. No unverified offline JAR extraction.
- No Docker images, Compose, manifest, dependency or storage schema changes. See INSTALL-SPRINT-05.3.4.md.

## Sprint 05.3.3.1 — Assignment checklist, catalogue discovery and removal
- Show every lab in one checkbox list; existing active labs are checked, withdrawn labs can be reassigned with their original history.
- Configure assigned APPSEC before provisioning: discover the actual local Juice Shop image catalogue without starting or pulling an image, or use a verified running instance as fallback; cache metadata only.
- Remove participants/groups without live resources: preserve historical sessions/artifacts, revoke access, archive historical records and expose them in Learning. Empty records are deleted.
- No Compose, image or dependency changes. See INSTALL-SPRINT-05.3.3.1.md.

## Sprint 05.3.3 — Participant lab assignments
- Replace group-level editing in the dashboard with per-assignment selection; new assignments use lab defaults (all APPSEC objectives) unless explicitly customized. No named profile manager.
- Add reusable checklist UI for lab selection, individual and batch objective configuration, per-assignment revision history, and instructor-led versus autonomous execution policy. Autonomous scope requires explicit objectives and locks once the session leaves NEW.
- Withdraw NEW/DESTROYED assignments without deleting educational history, revoke invitations, prevent lifecycle mutations, keep exports available, and restore the original assignment explicitly.
- Preserve previous APPSEC scope and collectors, add assignment context to new assigned progress attempts. No image, Compose, manifest or dependency change. See INSTALL-SPRINT-05.3.3.md.

## Sprint 05.3.2 — APPSEC curricula and WebGoat progress
- Configure reusable group defaults and per-session Juice Shop/WebGoat objectives from the group dashboard; bulk-create unassigned APPSEC sessions without Docker changes. Persist observed catalogues and show assigned scope in participant portal.
- Collect WebGoat lesson/assignment observations via normal authentication and fixed, verified local endpoints. Passwords are operation-local. Keep WebWolf as a helper, no independent scoring.
- Store scoped observations and historical definitions; no Moodle integration, automatic grade, image or dependency change. See INSTALL-SPRINT-05.3.2.md.

## Sprint 05.3.1 — Juice Shop progress observations
- Add a dedicated, ungraded progress collector with fixed read-only Juice Shop endpoint, catalogue discovery and optional configured challenge keys. Normalize observations into immutable JSON evidence, preserving missing and disabled states.
- Add group and participant progress views, history and scoped JSON export, with explicit freshness and failure states. No grades, Moodle, dependencies, Compose, images or SQLite schema changes. See INSTALL-SPRINT-05.3.1.md.

## Sprint 05.2.9 — Navigation and gateway performance
- Open files/folders with a single click, keep management actions on right-click or modifier selection; cancel stale reads, prepare download tickets on demand only.
- Verify all deployed endpoints in one targeted Docker inspect per session every two seconds at most, with read-only SQLite checks on every request and full validation on launch.
- Workstation image ghde-terminal:0.2.2-dev; offline rebuild from 05.2.8. See INSTALL-SPRINT-05.2.9.md.

## Sprint 05.2.8 — Participant file manager and PC transfers
- Add binary upload, folder import and external/internal drag-and-drop, copy/cut/paste, rename, delete, individual and ZIP download; browser-dependent native drag-out with explicit download fallback.
- Use bounded chunked uploads, portable path validation, no-clobber publication, protected educational roots, session-scoped download tickets and existing gateway isolation.
- Share the same workspace and artifact collector. Bump workstation image to ghde-terminal:0.2.1-dev; include an offline rebuild Dockerfile using the already installed 05.2.7 image. See INSTALL-SPRINT-05.2.8.md.

## Sprint 05.2.7 — Participant workstation and web editor
- Add Vim, Nano and tree; version the workstation image as ghde-terminal:0.2.0-dev.
- Run a lightweight non-root workspace text editor alongside ttyd, exposing a second dynamic loopback endpoint through session-scoped gateway access.
- Folder explorer, create file/folder, multi-tab UTF-8 editing, basic syntax highlighting, revision-aware atomic saves and workspace-scoped file operations.
- Update both lab manifests and Compose files, dual health checks and regression tests. Backup and reprovision are required. See INSTALL-SPRINT-05.2.7.md.

## Sprint 05.2.6 — Workspace capture visibility and direct exchange
- Read-only session inspection no longer competes with the exclusive lifecycle/collection lock; suppress access on a concurrent persisted deployment change.
- Show latest verified snapshot file count, preview, source container and explicit empty/failed states; focus a single collection target automatically and persist collection lock failures.
- Deliver trainer documents directly to workspace/exchange with verified content and no overwrite. Old delivery folders remain unchanged.
- Add regression tests for lock contention, workspace TAR-to-ZIP, empty captures and direct delivery. See INSTALL-SPRINT-05.2.6.md.

## Sprint 05.2.5 — Participant portal session isolation
- Bind the participant portal URL, browser credential, session API and gateway launch to the same explicit session ID. Multiple participant tabs in one browser no longer share one portal credential.
- Display participant ID, reject unscoped legacy launches, migrate unused legacy invitations and require renewal of previous activated access.
- Add multi-session regression tests. No Docker or database schema changes. See INSTALL-SPRINT-05.2.5.md.

## Sprint 05.2.4 — Direct workspace export and delivery confirmation
- Add workspace capture independent of lab learning manifests, with separate immutable captures of the standard workspace and the read-only lab resources in one ungraded system attempt.
- Export the latest complete capture directly into workspace/ and ressources/ folders (per participant for group exports), with no nested exercise/attempt ZIPs; keep historical artifact export separately. Never silently substitute older resources for a failed latest capture.
- Harden document delivery with an ASCII-safe receiver argument envelope, a required receipt verifying the delivered file list and hashes, and the exact destination shown in Recent operations. No image, Compose, manifest or database schema change.
- Add tests and installation instructions. See INSTALL-SPRINT-05.2.4.md.

## Sprint 05.2.3 — Trainer document exchange
- Send multiple arbitrary documents from the private Learning dashboard to selected sessions within a group/lab. Files are staged temporarily and copied to a new delivery-specific directory in the participant exchange workspace; the non-root runtime receiver verifies content and never overwrites existing files.
- Preserve per-session delivery audit metadata (file names, sizes, SHA-256, timestamps, status, destination) with an additive SQLite learning schema v3 migration. A failed or stopped session does not block delivery to other selected running sessions.
- No new Python dependencies, image build or Compose changes. Existing correction/collection/export workflows remain unchanged. See INSTALL-SPRINT-05.2.3.md.

## Sprint 05.2.2 — Learning dashboard
- Add trainer-only Learning tab and versioned API over the existing learning engine: scoped group/lab/session selection, fresh attempts, operation polling, persisted artifact/collection/release history.
- Export verified individual artifacts or a selected-session bundle including a manifest, with bounded size and no client-controlled disk paths.
- Publish selected, hash-confirmed correction files to explicitly selected sessions; new assignments cannot expand the release scope.
- Fix Windows Docker diagnostic output decoding (UTF-8 binary stdout); preserve existing deployment profiles and runtime data.
- Add application/HTTP tests; no automatic evaluation, public endpoint or database schema change. See INSTALL-SPRINT-05.2.2.md.

## Sprint 05.2.1 — Windows hotfix
- Publish corrections using a binary TAR stream with explicit POSIX mode 0644 and root ownership, independent of host filesystem permissions. Supports stopped containers.
- Verify TAR permissions/ownership and binary subprocess input in unit tests.
- Refresh editable package dependencies before running tests (including the existing websockets requirement).

## Sprint 05.2.1 — Workspace Standardization & Correction Release
- Standardize the participant workspace at `/home/student/workspace/{exercises,projects,exchange,livrable}` and create it idempotently at workstation startup.
- Mount each lab's `ressources/` directory read-only at `/opt/ressources`; the Docker validator permits only this narrowly scoped workstation bind mount.
- Keep reference solutions in the lab's host-side `correction/` directory, flat and unmounted. Explicit trainer publication copies selected files to `/opt/correction/`.
- Add group/participant correction release, per-file hash/size checks, partial outcomes, pending/final audit records and SQLite learning schema v2 migration.
- Add a whole-workspace collection exercise for AppSec and the OT draft, plus CLI commands `correction-list`, `correction-release` and `correction-history`.
- Dashboard UI, scheduled release, Moodle and Proxmox publishing remain later work. See `INSTALL-SPRINT-05.2.1.md`.

## 0.3.0.dev0 — 2026-12-15

- Sessions : nouvelle action destructive `reprovision` disponible en CLI et dans le Dashboard ; elle conserve l'affectation (groupe, participant, session, lab) et recrée uniquement les ressources Docker de la session.
- Docker : nettoyage ciblé par labels `com.docker.compose.project`, indépendant du fichier Compose courant ; conteneurs, réseaux et volumes dédiés sont supprimés, les images partagées sont conservées.
- Inspection : observation Docker indépendante du hash Compose ; un écart de configuration est signalé sans bloquer la lecture, et les anciens liens d'accès ne sont pas retournés.
- Sécurité : vérification des labels de propriété avant suppression et prévalidation de la configuration et de toutes les images avant destruction.
- Tests : 138 tests unitaires passent avec le simulateur Docker ; recette avec un vrai moteur Docker Windows à effectuer.

## 0.3.0.dev0 — 2026-12-14

- Core Python : catalogue, validation des manifestes et imports de groupes JSON.
- Stockage SQLite : groupes, participants, sessions et ressources.
- Backend Docker Compose : cycle de vie individuel par session et construction explicite des images réutilisables.
- Dashboard privé local : premier incrément FastAPI/Jinja2 en lecture seule (Overview, catalogue, API de consultation).
- Tests unitaires du Core, du backend Docker simulé et du dashboard.

## 0.1.0-draft — 2026-12-13

- Initialisation documentaire et structure du monorepo GHDE-Labs.
- Décision proposée Docker-first et isolation Proxmox pour le public.
- Inventaire de migration V2.4 et spécification OT-001.
- Contrat de session, critères de sécurité et roadmap.

## Sprint 04.1 — Access layer and deployment profiles
- Add local gateway and guarded LAN pilot configuration; legacy loopback demo unchanged by default.
- Add stable per-session application origins, one-use launch tickets, scoped cookies, HTTP and WebSocket forwarding, grant/state rechecks and revocation.
- Add real loopback HTTP/WebSocket fixture tests with SQLite and simulated runtime discovery.
- Internet mode reserved; real Docker/browser and LAN isolation still require validation. See INSTALL-SPRINT-04.1.md.

## Sprint 04.2 — Private LAN deployment
- Add non-activating LAN draft generation and read-only server readiness checks (DNS, IP, Docker published ports, optional live HTTP).
- Require an explicit private training CIDR; reject out-of-subnet peers for HTTP and WebSocket without trusting forwarded headers.
- Show the configured portal origin in the administration interface.
- Preserve the local and future commercial contracts; no automatic firewall, DNS, runtime or data changes.
- See INSTALL-SPRINT-04.2.md for two-device acceptance tests. Physical LAN and containment are not validated by unit tests.

## Sprint 05.1 — Learning Data Model & Artifact Store
- Optional per-lab `learning.yaml` and schema; versioned exercise snapshots and independent attempts tied to the existing session IDs.
- Additive SQLite learning tables with independent component schema; structured JSON events, trainer-assigned assessment records and artifact metadata.
- Standalone filesystem artifact adapter for files and directory ZIP snapshots, size and entry limits, integrity-checked export and local trainer CLI.
- Preserve collected evidence across technical lifecycle operations. No Docker collector, web upload, automatic grading or Moodle network integration yet.
- Provider-neutral storage contracts and optional external LMS references. See INSTALL-SPRINT-05.1.md.

## Sprint 05.2 — Collectors Engine
- Add a runtime-neutral collector service and a Docker adapter with session ownership, lifecycle locking, pinned exercise definitions and runtime configuration checks.
- Collect files/directories through bounded TAR staging, explicit non-root command/test outputs and GET responses from declared local endpoints. Preserve provenance and per-collector batch status; partial successes remain accessible.
- Add `learning collect <attempt_id> [--collector <id>]` and `APPSEC-COLLECT-DEMO`; no changes to Compose/images or learning database schema. No automatic scoring, application-specific progress or Moodle integration.
- See INSTALL-SPRINT-05.2.md for real Docker acceptance tests and current limits.

## Sprint 05.4.2.7 — 2026-12-25
- Réorganisation de l’onglet participant « Mes fichiers » avec export/import du workspace côte à côte.
- Ajout des exports des corrigés publiés et de l’archive complète workspace + ressources autorisées + corrigés publiés.
- Extension de l’API d’archive workstation avec contrôles de chemins, types de fichiers, nombre d’entrées et taille.
- L’import reste volontairement limité au workspace.

## 05.4.2.13.1
- Difficultés par défaut Find It 3 / Fix It 4, exceptions facultatives par étape et par challenge. Compatibilité des anciennes configurations explicites. Notation réelle toujours verrouillée.
