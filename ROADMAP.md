# Roadmap — GHDE-Labs

**Version du Core :** `0.3.0.dev0`  
**État :** prototype local  
**Mise à jour :** 25 décembre 2026

Les sprints sont réalisés progressivement, sans date de livraison imposée. Les critères de sécurité de `docs/security/SECURITY.md` restent obligatoires avant toute exposition à des utilisateurs non fiables ou toute commercialisation.

## Baseline 05.4.0 — Consolidation du modèle (fonctionnel 05.3.6.4.2)

- [x] Actualiser l'architecture et les guides utilisateurs à partir du dépôt.
- [x] Générer un portail documentaire statique consultable hors ligne.
- [x] 05.3.4.10 — Lecture directe Juice Shop dans le portail participant, indépendante de la collecte formateur.
- [x] 05.3.5.1 — Contrat générique d'évaluation, registre, versionnement et persistance.
- [x] 05.3.5.2 — Évaluateur Juice Shop (difficulté et objectifs affectés).
- [x] 05.3.5.3 — Archives pédagogiques, historique des notes, exclusion des challenges désactivés.
- [x] 05.3.5.4 — Évaluateur manuel à grille, éditeur/import/export JSON, validation et publication.
- Hors feuille de route immédiate : évaluation automatique de code, fichiers et configurations.
- [x] 05.3.5.5 — Plusieurs évaluateurs par lab, affectation individuelle, résultats indépendants.
- [x] 05.3.5.6 — Dossier pédagogique hors ligne (HTML, CSV, JSON), archives sélectives.
- [x] 05.3.5.7 — Progression individuelle et composite avec pondérations indépendantes des notes.
- [x] 05.3.5.8 — Organisation des cartes des évaluateurs.
- [x] 05.3.6 — Note composite pondérée fondée sur les publications, portail et archives.
- [x] 05.3.6.1 — Publications automatiques intermédiaires et clôture pédagogique explicite.
- [x] 05.3.6.2 — Publication provisoire des grilles manuelles complètes et reprise après amélioration du travail.
- [ ] Politique de finalisation autonome/commerciale (à définir avant commercialisation).
- [x] 05.3.6.3 — Demandes d’évaluation et de réévaluation, capture facultative, file de correction et historique.
- [x] 05.3.6.4 — Réorganisation Learning en cinq vues, sans changement des workflows ni des API.
- [x] 05.3.6.4.1–2 — Visibilité de toutes les définitions affectées, navigateur global des artefacts.
- [x] 05.4.0 — Revue conceptuelle, clarification du vocabulaire et documentation technique actualisée, libellés compatibles.
- [x] **05.4.0 :** installation et tests confirmés par GHDE Formation ; recette fonctionnelle complète non attestée.
- [x] 05.4.1 — Description pédagogique : activités, consignes, livrables et ressources ; références facultatives aux évaluations, personnalisation individuelle et visibilité. Fonctionnel confirmé par GHDE Formation.
- [x] 05.4.2 — Politique d’évaluation et publication indépendante du moteur : configuration, révisions et export ; activation autonome non implémentée. Recette utilisateur à effectuer.
- [x] 05.4.2.1 — Contrat générique et interface commune des évaluateurs : consulter, collecter les données seules, configurer contenu/barème, évaluer ; recette utilisateur à effectuer.
- [x] 05.4.2.2 — Portail participant : navigation latérale persistante, vues Parcours, Applications, Progression et Notes ; sans nouvelle action métier. Recette navigateur utilisateur à effectuer.
- [x] 05.4.2.2.1 — Présentation du portail participant : en-tête compact avec état, navigation avec icônes et onglet Évaluation ; recette visuelle utilisateur à effectuer.
- [x] 05.4.2.2.2 — Nettoyage de Parcours : les challenges Juice Shop restent dans Progression, les activités restent visibles.
- [x] 05.4.2.3 — Mes fichiers : export workspace et ressources, analyse/restauration ZIP, téléchargement des livrables liés à chaque évaluation ; recette Docker et navigateur à réaliser.
- [x] 05.4.2.3.1 — Correctifs de prévisualisation et action commune d’export des données d’évaluation ; recette Docker Desktop à confirmer.
- [x] 05.4.2.3.2 — Formats ZIP direct/historique et vérification du contrat de restauration workstation ; recette Docker Desktop à confirmer.
- [x] 05.4.2.3.3 — Correction OverlayFS du workspace créé à l’exécution ; validation du nouveau build Docker Desktop à confirmer.
- [ ] 05.4.2.4 — Maintenance/versionnement des images et persistance : différé, non inclus dans ce patch.
- [x] 05.4.2.5.1 — Architecture i18n commune et catalogue FR/EN.
- [x] 05.4.2.5.2 — Internationalisation du Dashboard.
- [x] 05.4.2.5.3 — Internationalisation du portail participant.
- [x] 05.4.2.5.4 — Sélecteur, mémorisation et tests automatisés ; recette navigateur et Windows à confirmer.
- [x] 05.4.2.6 — Publication manuelle de corrigés depuis le poste du formateur, sans dépôt préalable.
- [x] 05.4.2.10.1 — Ajustements ergonomiques du portail participant : demandes repliables par évaluation et progression sans détail challenge Juice Shop.
- [ ] 05.4.3 — Parcours autonome, selon les politiques validées.
- [ ] 05.4.4 — Revue finale des responsabilités, contrats et manuels avant Moodle.
- [ ] Après validation pédagogique : contrat de restitution de la note pratique finale indépendant du LMS.
- [ ] 06 — Moodle optionnel, après validation des deux étapes précédentes ; instance de développement séparée, identités et résultats.
- [ ] 05.5 — Soumission officielle des travaux.

Puis enrichissement des labs OT et industrialisation. La [baseline](docs/README.md) distingue les fonctionnalités existantes des objectifs. Les listes de sprints plus anciennes ci-dessous sont conservées pour leur historique ; elles ne priment pas sur l'état courant documenté.

## Sprint 01 — Terminal Web

**État : réalisé pour le prototype local.** Image ttyd, utilisateur non privilégié `student`, accès terminal et mesures initiales.

## Sprint 02 — Core générique

**État : réalisé pour le prototype local.** Modèles Lab/Group/Participant/Session, validation des manifestes et JSON, import atomique et idempotent, persistance SQLite et CLI.

## Sprint 03 — Backend Docker

**État : réalisé pour le prototype local, sous réserve des limites documentées.** Projet Compose par session, ports dynamiques, réseaux et ressources propres, cycle de vie, healthchecks, construction explicite des images et réutilisation d'une image commune au provisionnement. Les tests unitaires couvrent le moteur simulé ; les tests réels et de sécurité ne remplacent pas une recette de production.

## Sprint 03.5 — Dashboard privé local

**État : en cours.**

- [x] Ajouter FastAPI et Uvicorn au projet.
- [x] Créer l'application Web locale et les pages Overview / Lab Catalog en lecture seule.
- [x] Lier le serveur à `127.0.0.1` et filtrer les en-têtes Host.
- [x] Ajouter les en-têtes HTTP de sécurité et désactiver OpenAPI interactif.
- [x] Ajouter les tests du premier incrément.
- [x] Introduire les ports applicatifs et les adaptateurs YAML/SQLite/Docker pour découpler le dashboard du Core.
- [x] Ajouter les routes de lecture versionnées `/api/v1` et conserver les alias locaux historiques.
- [x] Comparer les états persistés SQLite aux observations Docker ponctuelles sans réconciliation destructive.
- [ ] Valider l'installation et le démarrage de cette séparation sur le PC Windows de développement.
- [x] Ajouter la gestion des groupes et participants (création, affectation, import JSON et Dry-run).
- [x] Ajouter les opérations de cycle de vie des sessions avec confirmations explicites et tâches asynchrones.
- [x] Ajouter les opérations de préparation, pull et build des images sous forme de tâches suivies.
- [x] Ajouter les diagnostics, journaux bornés, feuilles d'accès locales et portail participant de démonstration.
- [x] Ajouter le reprovisionnement ciblé d'une session, indépendant du hash Compose historique, avec nettoyage Docker par labels.
- [x] Documenter l'exploitation des groupes, sessions et du reprovisionnement.
- [ ] Réaliser la recette complète avec Docker Desktop sur le PC Windows de développement.

## Sprint 04 — Migration Secure Development V2.4

- [ ] Geler et préserver l'archive V2.4 de référence.
- [ ] Établir une recette fonctionnelle de référence.
- [ ] Migrer Juice Shop, WebGoat/WebWolf et les comptes applicatifs.
- [ ] Adapter le Compose et le manifeste au Core générique.
- [ ] Comparer les fonctions avec la V2.4, sans régression.

## Sprint 05 — Automatisation pédagogique

- [x] 05.1 — Modèle pédagogique et stockage des artefacts autonome.
- [x] 05.2 — Collecteurs génériques Docker, interface runtime indépendante, CLI et tests simulés; recette Docker réelle validée par l'utilisateur.
- [x] 05.2.1 — Workspace standardisé, ressources en lecture seule, collecte récursive et publication/audit des corrigés.
- [x] 05.2.2 — Dashboard Learning privé : collecte individuelle/groupée, historique, export ZIP vérifié et publication ciblée des corrigés. Recette Windows/Docker à effectuer.
- [x] 05.2.3 — Échanges formateur vers participants : dépôt de documents depuis Learning, envoi individuel/groupé dans exchange, historique persistant et résultats par session. Recette Windows/Docker à effectuer.
- [x] 05.2.4 — Collecte et export directs du workspace avec ressources, historique séparé des exercices, confirmation technique des livraisons. Recette Windows/Docker à effectuer.
- [x] 05.2.5 — Correction de l’isolation des onglets du portail : URL, cookie et lancement liés à la session. Recette Windows/Docker à effectuer.
- [x] 05.2.6 — Collecte pendant les inspections du portail, aperçu de la dernière capture et livraison de documents directement dans exchange. Recette Windows/Docker à effectuer.
- [x] 05.2.7 — Workstation commune avec Vim, Nano, tree et éditeur de code web par participant, connecté au même workspace. Construction de l’image et recette Windows/Docker à effectuer.
- [x] 05.2.8 — Gestionnaire de fichiers, import PC, transfert inverse par téléchargement/ZIP ou drag-out Chromium, gestion récursive et rebuild hors ligne. Recette Windows/Docker à effectuer.
- [x] 05.2.9 — Navigation directe et optimisation de la passerelle ; mesure sur Windows à effectuer.
- [ ] 05.3 — Vérifications et observations propres aux activités pédagogiques, sans dupliquer la notation officielle du LMS.
  - [x] 05.3.1 — Collecteur de progression Juice Shop, catalogue, sélection de clés par TP, tableau individuel/groupe et export JSON non noté ; recette Windows/Docker à effectuer.
  - [x] 05.3.2 — Collecteur WebGoat, catalogues observés, périmètres pédagogiques APPSEC configurables par groupe et participant ; recette Windows/Docker à effectuer.
  - [x] 05.3.3 — Configuration pédagogique par affectation du lab, valeurs par défaut du catalogue, modifications individuelles/collectives, modes accompagné/autonome et historique, retrait/restauration de lab. Recette Windows/Docker à effectuer. Aucun gestionnaire de profils nommés à ce stade.
  - [x] 05.3.3.1 — Liste d’affectation unique, découverte Juice Shop depuis l’image locale avant provisionnement, suppression avec archivage de participants/groupes ; recette Docker réelle à effectuer.
  - [x] 05.3.4 — Tableau de progression pédagogique individuel/collectif APPSEC, configuration à chaud dans Learning, collecte par fournisseur, découverte directe du menu WebGoat de référence et réutilisation du cache. Recette Windows/Docker à effectuer ; extraction JAR hors ligne non validée.
  - [x] 05.3.4.1 — Retirer la sélection WebGoat et les identifiants ; collecteur serveur sur checkpoint HSQLDB fermé, artefacts repliables. Tests simulés ; validation du schéma réel 2025.3 et recette Docker à effectuer.
  - [x] 05.3.4.2 — Suspendre la collecte WebGoat (application de pratique conservée) ; préserver Juice Shop et les historiques ; rendre Attempt history repliable.
  - [x] 05.3.4.3 — Rendre les historiques de correction et de remise de documents repliables avec compteurs et état par session ; replier les aperçus Files par défaut, ajouter Hide challenges.
  - [x] 05.3.4.4 — Un seul bouton Show/Hide pour les détails de progression.
  - [x] 05.3.4.5 — Tableau personnel de progression Juice Shop dans le portail participant (dernière collecte formateur) et lanceurs PowerShell indépendants.
  - [x] 05.3.4.6 — Portail participant : environnement, parcours pratique et progression à gauche, applications à droite ; disposition adaptative.
  - [x] 05.3.4.7 — Messagerie pédagogique : groupe, privé formateur/participant, historiques, non lus, configuration par groupe ; recette navigateur et réseau réel à effectuer.
  - [ ] Option reportée : réévaluer la collecte WebGoat uniquement sur besoin pédagogique explicite et interface interne validée.
  - [ ] 05.3.5 — Évaluateurs spécifiques aux activités, sans moteur de notation universel.
- [ ] 05.4 — Bilans, exports des résultats et feedback formateur.
- [ ] 05.5 — Soumission des travaux depuis le portail participant, avec futur adaptateur LMS.
- [ ] Prévoir les comptes applicatifs automatisés, la collecte avant cycle de vie, les règles de reset pédagogique et les modèles réutilisables de configuration seulement si un besoin apparaît.

## Sprint 06 — Lab sécurité industrielle

- [ ] Définir les réseaux IT/DMZ/OT et les routes explicites.
- [ ] Ajouter firewall, service DMZ et PLC simulé.
- [ ] Développer scénarios, exercices, corrigés, critères et collecteurs spécifiques à l'OT.
- [ ] Valider la segmentation et les communications interzones.

## Sprint 07 — Contenu pédagogique

- [ ] Supports, TP, corrigés et ressources.
- [ ] Parcours initiation/avancé et guides formateur.
- [ ] Critères et modalités d'évaluation spécifiques aux formations.

## Sprint 08 — Intégration Moodle (optionnelle pour GHDE-Labs)

- [ ] Étudier LTI 1.3 et AGS, association activité Moodle à un lab et à une configuration.
- [ ] Associer les identités Moodle aux groupes et sessions GHDE-Labs.
- [ ] Provisionnement et collecte automatisés, transmission des résultats lorsque pertinente.
- [ ] Articuler la soumission des livrables et tester le parcours local et distant.
- [ ] Maintenir le fonctionnement autonome du dashboard formateur sans Moodle.

## Sprint 09 — Industrialisation et commercialisation

- [ ] Mesurer la capacité et dimensionner le serveur dédié Linux.
- [ ] Valider le backend d'isolation des sessions publiques.
- [ ] Reverse proxy TLS, authentification/autorisation, révocation, quotas, expiration et contrôle des sorties réseau.
- [ ] Configurer sauvegardes, supervision et procédures d'incident.
- [ ] Vérifier licences, RGPD, conditions commerciales et rétention.
- [ ] Réaliser les tests de charge et la recette de sécurité formelle.
- [ ] Autoriser la commercialisation uniquement après validation de tous les critères bloquants.

## Règles de passage

Le passage d'un sprint au suivant ne vaut pas validation de sécurité pour la production. Le prototype Docker local est destiné au développement et aux formations contrôlées ; il ne doit pas héberger des utilisateurs publics ou non fiables avant validation de l'architecture d'isolation et des contrôles de sécurité.

### Roadmap revision (Sprint 04.1)

1. Access layer and deployment profiles: local pilot implemented; isolated LAN validation pending.
2. Learning Engine & Analytics: generic learning events, results retained outside container lifecycle, trainer dashboard.
3. Industrial cybersecurity lab: reusable IT/DMZ/OT environment and scenario adapters.
4. Pedagogical content and assessment engine.
5. Moodle integration.
6. Commercial deployment and hardening: same core and logical access contracts, production adapters and isolation, not a separate product.

### Sprint 04.2 — LAN deployment
- [x] Generate separate LAN deployment draft without overwriting the local profile.
- [x] Diagnose server IP, DNS, wildcard DNS, published Docker ports and live HTTP.
- [x] Enforce training CIDR at direct LAN HTTP/WS ingress.
- [ ] Verify on the physical training network with two devices and controlled containment checks.
- Next: Sprint 05 — Learning Engine & Analytics, external persistence of educational results across reprovision.


## Intégration Moodle (ordre proposé)

- 06.1 — Instance Moodle Docker de développement indépendante.
- 06.2 — Administration des connexions Moodle.
- 06.3 — Import et synchronisation des groupes et participants (Moodle source d'identité pour les groupes associés ; gestion autonome conservée).
- 06.4 — Accès au portail via LTI 1.3.
- 06.5 — Association activité Moodle / lab.
- 06.6 — Transmission des seules notes pratiques finales publiées.
- 06.7 — Consultation des résultats pédagogiques Moodle.
- 06.8 — Politiques d’automatisation commerciale.

### Sprint 05.4.2.7 — Exports participant étendus
- [x] Réorganiser « Mes fichiers » : export/import workspace côte à côte.
- [x] Ajouter l’export des corrigés publiés au participant.
- [x] Ajouter l’export complet workspace + ressources autorisées + corrigés publiés.
- [x] Conserver les contrôles d’accès par invitation/session et les limites d’archives.
- [ ] Recette Windows/Docker Desktop et vérification sur plusieurs sessions.


### 05.4.2.8 — Centralisation de la configuration des évaluateurs
- [x] Catalogue et détail laboratoire en consultation seule des évaluateurs disponibles.
- [x] Affectation et configuration individuelles conservées dans Participants → Learning.
- [x] Préservation des configurations et résultats existants ; aucun changement de données.

### 05.4.2.9 — Vue générique de la progression par évaluateur
- [x] Synthèse du groupe par instance d'évaluation (pas par type d'évaluateur).
- [x] Détail individuel pour les évaluations affectées ; états indisponibles ou non affectés explicites.
- [x] Juice Shop et Reporting via les projections existantes, sans modification de la notation.
- [x] Interface bilingue ; conservation du suivi composite et des observations techniques.
- [ ] Recette visuelle sur Windows avec les sessions réelles.

### 05.4.2.10 — Contextualisation des demandes d’évaluation dans le portail participant
- [x] Rattacher les demandes ouvertes, le formulaire et l'historique à chaque carte, par identifiant.
- [x] Afficher les demandes historiques même après retrait ou absence de publication.
- [x] Préserver le service existant, la politique d'éligibilité, le Dashboard formateur et les captures optionnelles.
- [x] Actualisation commune, cloisonnement de session et catalogue FR/EN.
- [ ] Recette visuelle sur un portail participant en conditions réelles.


## Sprint 05.4.2.10.2 — Séparation du suivi pédagogique et technique
- [x] Retirer le panneau d'observations techniques Juice Shop de Dashboard → Suivi de la progression.
- [x] Conserver les indicateurs génériques par évaluateur et les actions de collecte dans l'onglet Évaluation.
- [x] Aucun changement du moteur, des API ou des images Docker.

## GHDE Juice Shop Coding Challenges — évaluateur indépendant

| Sprint | Périmètre |
|---|---|
| 05.4.2.11 | Socle technique et découverte : identité du runtime, métadonnées et catalogue en lecture seule. Correctif 05.4.2.11.1 : schéma réel 20.2.0 validé sur le relevé fourni ; recette de découverte confirmée sur p1 et p2. |
| 05.4.2.12 | Collecte et export confirmés sur p1/p2 ; états de référence 20.2.0 à confirmer sur le Score Board avant notation. |
| 05.4.2.13 | Affectation individuelle versionnée, difficulté GHDE 1–6 par étape, barème 40/60, calcul pur et verrou de notation réelle implémentés ; recette CLI à réaliser. |
| 05.4.2.13.1–.13.2 | Barème par défaut 3/6–4/6, exceptions individuelles ; sélection automatique des objectifs disponibles à la première activation, avec conservation des révisions et verrou de notation. |
| 05.4.2.14 | Dashboard et portail : contrat commun, configuration, progression indépendante, export JSON, résultats/historique et FR/EN ; notation conditionnée à la revue locale. |
| 05.4.2.15 | Regroupé avec 05.4.2.14 : tests automatisés multi-participants et documentation. Recette visuelle réelle encore requise. |

L'évaluateur est activé seulement lorsque sa collecte et son calcul sont validés.
L'évaluation autonome par le participant (05.4.3.1) reste séparée.
