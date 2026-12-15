# Architecture GHDE-Labs

Version 0.3.0-dev — architecture du prototype local. Les composants de production restent à réaliser.

## 1. Vue logique

```mermaid
flowchart TD
  U[Participant navigateur] --> M[Moodle distant]
  U --> P[Passerelle HTTPS et terminal Web]
  M -->|Lancement LTI 1.3 futur| A[Lab Manager API]
  P -->|Autorisation de session| A
  A --> DB[(Etat sessions et droits)]
  A --> B[Contrat backend]
  B --> D[Docker local / privé]
  B --> V[Proxmox production]
  V --> VM[VM Linux individuelle + Docker]
  D --> L1[Composition du lab]
  VM --> L2[Même composition du lab]
  P -->|WebSocket autorisé| L1
  P -->|WebSocket autorisé| L2
  F[Dashboard formateur] --> A
```

La flèche Moodle représente un lancement LTI effectué via le navigateur ; l'API d'administration Proxmox n'est jamais publique. Les flèches d'accès aux sessions sont logiques, pas des connexions réseau directes depuis Internet. La passerelle est distincte du réseau d'administration.

## 2. Séparation des responsabilités

| Couche | Responsabilité | Ne doit pas |
|---|---|---|
| `models.py` / domaine | Modèles et règles métier | Importer FastAPI, SQLite ou Docker |
| `application/` | Cas d'usage, services, ports et DTO | Connaître les commandes ou protocoles d'infrastructure |
| `infrastructure/adapters/` | Adaptateurs YAML, SQLite, Docker, puis PostgreSQL/Proxmox | Contenir des règles de présentation ou d'autorisation commerciale |
| `web/` | Dashboard HTML et API HTTP versionnée | Accéder directement à SQLite, Docker ou au système de fichiers métier |
| `cli.py` | Interface opérateur en ligne de commande | Dupliquer les règles métier |
| `labs/` | Manifeste, topologie, scénario, exercices, tests | Gérer les identités globales ou appeler Proxmox |
| `images/` | Images réutilisables, versions, dépendances | Contenir des secrets ou données stagiaires |
| `integrations/moodle/` | Identité LTI et droits issus de Moodle | Exposer Proxmox ou accepter un identifiant non vérifié |
| `infra/` | Déploiement hôte, réseaux, sauvegardes | Définir les exercices |

Le câblage des adaptateurs est centralisé dans `wiring.py`. Le dashboard appelle les services applicatifs ; la CLI et les futures intégrations pourront appeler les mêmes services sans dépendre de l'interface Web. Voir [ADR-0004](ADR-0004.md).

## 3. Modes de déploiement

**DEV :** Docker Engine + Compose sous Linux natif ou Docker Desktop Windows. WSL2 est une option d'exécution, pas une dépendance du cœur. Un projet Compose par session. Le Core Python et la CLI fonctionnent indépendamment du dashboard. Le dashboard est un adaptateur HTTP FastAPI/Jinja2 qui consomme les services applicatifs ; il écoute sur `127.0.0.1` et reste en lecture seule dans son premier incrément. Les API de lecture sont versionnées sous `/api/v1`. Utiliser uniquement des comptes de test et un accès local. Pas d'exposition publique.

**PRIVATE :** Docker sur un hôte maîtrisé, usage encadré. Cette option exige une analyse des risques et des tests d'isolation même sur réseau privé. Le réseau privé seul n'est pas une garantie.

**PUBLIC :** serveur dédié Proxmox bare metal ; une VM Linux par session, Docker à l'intérieur. Les VM sont clonées depuis une image de référence versionnée. La passerelle ne peut joindre que le service autorisé de chaque session. Le réseau de management et la politique de sortie sont imposés hors de la VM. L'authentification, les quotas et la recette sont obligatoires. Pas de lancement commercial avant validation.

### Adressage et portabilité

Les réseaux Compose de plusieurs sessions sur un même daemon doivent utiliser des sous-réseaux non chevauchants ; un allocateur et un rendu du plan IP sont nécessaires. Le nom de projet Compose seul ne résout pas les collisions IP. En production, les adresses pédagogiques peuvent être répétées dans des VM séparées, mais leurs adresses d'accès restent uniques. Les consignes doivent être paramétrées ou utiliser des noms DNS internes lorsque pertinent.

Le réseau d'accès au terminal est distinct des zones IT/DMZ/OT. Les routes interzones passent par le pare-feu pédagogique. Une interface d'accès supplémentaire ne doit jamais servir de route de contournement. Tester également les passerelles Docker, le routage hôte et IPv6.

## 4. Arborescence cible

```text
GHDE-Labs/
├── README.md
├── ROADMAP.md
├── CHANGELOG.md
├── docs/                 # architecture, sécurité, migration, développement
├── platform/             # API Python, domaine métier, CLI, stockage
├── backends/             # adaptateurs Docker et Proxmox
├── images/               # terminal, firewall, dmz, plc
├── labs/                 # une définition autonome par produit
│   ├── GHDE-OT-001/
│   └── GHDE-APPSEC-001/
├── services/             # gateway, dashboard, CTFd optionnel
├── integrations/moodle/  # adaptateur LTI, tests d'intégration
├── infra/                # dev, proxmox, production
├── scripts/              # commandes opérateur et outils Windows facultatifs
└── tests/                # tests transverses, sécurité, performance
```

## 5. Technologies retenues / différées

Docker Compose et terminal ttyd : prototype. Bash : conservation temporaire des utilitaires utiles. Python : noyau et CLI implémentés ; FastAPI/Jinja2 retenus pour le dashboard privé local. Stockage durable des sessions : choix à formaliser au jalon M4 (SQLite possible en prototype mono-processus, PostgreSQL envisagé en production). Reverse proxy : choix après POC authentification WebSocket. CTFd facultatif pour challenges ; Moodle gère les contenus et évaluations de base. Aucune dépendance à Guacamole, Kubernetes ou une interface graphique pour OT-001.

## 6. Capacité

Objectif initial en production : 1 VM par session, 2 vCPU, 2 Gio de RAM, disque dynamique de 20 Gio. Hypothèses non mesurées. Mesurer mémoire, CPU, taille images, stockage des sessions, démarrage à froid/chaud et concurrence (1, 2, puis charge cible). Conserver une marge pour le système, le proxy et les services. Le passage à Proxmox ne doit pas nécessiter de réécrire les scénarios Docker.


## 7. État d'implémentation au 14 décembre 2026

Le Core Python, le stockage SQLite, la CLI et le backend Docker Compose local sont présents dans `src/ghde_labs/`. Le dashboard privé est un adaptateur HTTP séparé des services applicatifs ; il ne consulte plus directement SQLite ni Docker depuis ses routes. Les observations Docker sont fournies par un adaptateur d'infrastructure. Les pages de consultation et l'API `/api/v1` sont implémentées ; les commandes de gestion, l'authentification distante, le gateway, PostgreSQL et le backend Proxmox restent à réaliser. Voir [ADR-0003](ADR-0003.md) et [ADR-0004](ADR-0004.md).
