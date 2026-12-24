# Architecture GHDE-Labs — état de référence

Référence applicative : **Sprint 05.4.0**, package `0.3.0.dev0`. Évaluateurs Juice Shop et manuel, notes et progression composites, archives pédagogiques et historique des publications.

## 1. Objet et frontière du produit

GHDE-Labs orchestre des environnements de TP individuels, leur accès par navigateur et la collecte de preuves pédagogiques. Le formateur gère des groupes, des affectations participant/lab et les opérations sur les environnements. La plateforme n'est pas un LMS généraliste. Elle calcule des résultats pratiques via des évaluateurs spécifiques ; les adaptateurs livrés sont Juice Shop et la grille manuelle. Elle doit fonctionner sans Moodle en présentiel ; le futur connecteur LMS ne doit pas imposer une réécriture des labs.

![Architecture logique actuelle](../diagrams/architecture.png)

Le diagramme montre les processus actuels. Sur un seul hôte, deux serveurs Python indépendants partagent le dépôt et la base locale. Le navigateur du participant n'accède pas au dashboard d'administration. En mode passerelle, les applications de sa propre session sont joignables via des origines distinctes ; leurs ports Docker restent publiés sur loopback.

## 2. Briques réellement présentes

| Brique | Situation au sprint 05.4.0 |
|---|---|
| Core Python | Modèles immuables, catalogue validé, groupes, inscriptions, cycle de vie |
| Stockage | SQLite local ; fichiers artefacts sur le disque de l'hôte |
| Runtime | Docker Compose, un projet distinct par session |
| Dashboard | FastAPI, Jinja2, CSS et JavaScript natif ; lecture et commandes |
| Portail participant | Serveur séparé, invitations à usage unique et cookies par session |
| Passerelle | HTTP/WebSocket vers les services autorisés, local et LAN sous conditions |
| Poste de travail | Terminal ttyd et éditeur Web Python, gestionnaire de fichiers |
| Collecte et suivi pratique | Profils de collecte (learning.yaml), relevés, collecteurs, artefacts, documents et corrections ; deux projections indépendantes de suivi et note |
| Description pédagogique | Objectifs APPSEC sélectionnables ; pas encore de contrat distinct pour consignes/livrables |
| APPSEC | Juice Shop, WebGoat et WebWolf ; progression Juice Shop uniquement |
| OT | Terminal et espace de travail ; topologie industrielle non réalisée |
| Messagerie | Privée formateur/participant et groupe, compteurs rouges, SQLite |
| Évaluation | Registre de types, définitions multiples, sélection individuelle, règles versionnées, Juice Shop et grille manuelle, résultats en %, publication provisoire/finale, demandes et note composite ; ancien assessment CLI conservé |
| Moodle | Contrats de références externes uniquement ; pas de LTI, client Moodle ni synchronisation |

## 3. Séparation des responsabilités

La référence terminologique et les cardinalités sont décrites dans le [modèle conceptuel](DOMAIN-MODEL.md). Le chapitre [contrats YAML](YAML-CONTRACTS.md) détaille les fichiers, champs et règles de résolution. Le [registre de revue](ARCHITECTURE-REVIEW.md) analyse les limites et la validation requise. Le sprint 05.4.0 n’introduit aucun changement de données ou de contrat d’exécution.

Le package est dans `src/ghde_labs`. Les répertoires historiques `platform/`, `backends/`, `services/` et `infra/` ne constituent pas des processus de production séparés ; ne pas leur attribuer les fonctions du package actif.

| Couche | Rôle |
|---|---|
| `models.py`, `backend.py` | Objets métier et contrat runtime |
| `application/` | Cas d'usage, validation opérationnelle et projections |
| `infrastructure/adapters/` | Accès concret SQLite, catalogue YAML, Docker |
| `storage.py`, `session_manager.py`, `docker_backend.py` | Persistance, orchestration, runtime effectif |
| `learning/` | Définition, collecte, historique, affectations, publication documentaire et moteur d’évaluation spécifique |
| `web/`, `cli.py` | Interfaces utilisateur et opérateur |
| `wiring.py` | Assemblage des services et adaptateurs |
| `labs/`, `images/`, `schemas/` | Définitions et ressources versionnées |

La séparation est effective mais progressive : certains modules applicatifs de learning utilisent des stores concrets, la CLI assemble aussi des dépendances et la gestion du runtime est locale. Ce n'est pas encore une architecture distribuée ni un remplacement PostgreSQL ou Proxmox prêt à brancher.

## 4. Déroulement d'une formation

1. L'opérateur prépare des images disponibles localement et valide son catalogue.
2. Il crée un groupe et des participants ; attribuer un lab crée une session NEW par triplet groupe/participant/lab.
3. Il configure éventuellement les objectifs APPSEC, puis provisionne les sessions.
4. Le manager vérifie le Compose, réutilise les images, crée un projet Docker et vérifie la santé.
5. Le formateur émet une invitation individuelle ; le participant l'active dans son navigateur.
6. La passerelle contrôle l'accès et résout les ports effectifs de la session ; un stop rend les applications indisponibles.
7. Le participant travaille ; le formateur demande une collecte, envoie des documents ou publie des corrigés.
8. Une collecte formateur enregistre un relevé de collecte (attempt historique), des événements et des artefacts. Le portail participant peut lire la progression Juice Shop en direct, sans persistance pédagogique, et affiche explicitement le dernier relevé enregistré si l'environnement est arrêté. Ce n'est pas une note.
9. Une évaluation produit un résultat versionné ; le formateur peut publier provisoirement ou valider puis publier définitivement. Les résultats publiés alimentent la note composite, distincte du suivi.
10. Avant destruction/recréation, collecter et exporter les travaux. L'historique déjà enregistré sur l'hôte reste indépendant du conteneur.

## 5. Déploiements

- **local-demo** : mode de repli sans fichier de configuration ; liens directs Docker uniquement pour démonstration locale, non protégés par le portail.
- **local** : profil explicite recommandé pour tester intégralement sur un seul PC, passerelle active, dashboard loopback 8765, portail loopback 8766.
- **lan** : profil conditionnel sur IPv4 privée, DNS dédié, vérifications et attestation d'isolation. Le dashboard demeure local. Voir le [guide réseau](NETWORK-ARCHITECTURE.md).
- **online** : mode réservé, explicitement refusé dans le code. Aucun service public ni accès commercial validé.

Docker Compose est la seule exécution prise en charge. La cible historique évoque des VMs Proxmox et PostgreSQL ; leur choix final reste ouvert. Le principe à préserver est l'isolement des utilisateurs et le découplage du runtime, pas la promesse d'un hyperviseur déterminé.

## 6. Capacité et dette technique

Les limites Compose APPSEC déclarent 256 Mio/0,5 CPU (workstation), 1 Gio/1 CPU (Juice Shop), 2 Gio/2 CPU (WebGoat), soit environ 3,25 Gio et 3,5 CPU de plafonds cumulés par session, hors système. Des plafonds ne sont pas une mesure de consommation réelle. Mesurer démarrage, RAM, CPU, disque, réseau et concurrence sur matériel cible. Les images externes sont taguées latest, donc la reproductibilité dépend des versions effectivement téléchargées.

L'état SQLite fait foi pour les affectations ; l'observation Docker décrit l'instant. Aucun écart ne déclenche de réparation destructive automatique. Les tâches dashboard sont suivies en mémoire du processus, tandis que leurs effets métier sont persistés. Pas de queue distribuée, quotas commerciaux, réconciliation globale, reporting LMS, politique de clôture commerciale ou contrat de restitution finale vers un LMS.

## 7. Références

[Composants](COMPONENTS.md) · [Données](DATA-MODEL.md) · [Sessions](SESSION-CONTRACT.md) · [Réseau](NETWORK-ARCHITECTURE.md) · [Pédagogie](EXTENSIBILITY.md) · [Sécurité](../security/SECURITY.md).

ADR historiques : [0001](ADR-0001.md), [0002](ADR-0002.md), [0003](ADR-0003.md), [0004](ADR-0004.md). Décision de consolidation : [0005](ADR-0005.md).
