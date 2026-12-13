# GHDE-OT-001 — Segmentation IT/OT

**Statut : spécification initiale** | **Public :** techniciens et ingénieurs IT/OT, administrateurs, consultants | **Durée cible :** 2 à 2 h 30 | **Prérequis :** IPv4, TCP/IP, bases Linux.

## Scénario

Une entreprise industrielle dispose d'une zone IT, d'une DMZ et d'une zone OT. Les règles interzones sont initialement trop permissives. Le participant analyse les flux nécessaires et configure un pare-feu Linux pour réduire les accès non justifiés, sans perturber le service métier simulé.

## Topologie

```mermaid
flowchart TD
  G[Passerelle terminal] --> W[Poste IT / ttyd]
  W --> I[Zone IT]
  I --> F[Pare-feu nftables]
  F --> D[Zone DMZ]
  F --> O[Zone OT]
  D --> S[Serveur Web / client de supervision]
  O --> P[PLC Modbus TCP simulé]
```

Le terminal ne doit pas pouvoir contourner le firewall par le réseau d'accès. Les actions de configuration du firewall se font par une interface ou commande dédiée à la session, sans donner accès à Docker ni au système hôte. Les droits nécessaires sont à valider lors du POC.

| Service | Adresse pédagogique de référence | Rôle |
|---|---|---|
| workstation | 10.10.10.10/24 | ttyd, Nmap, Curl, Tshark/Tcpdump, client Modbus |
| firewall IT | 10.10.10.254/24 | Routage et filtrage |
| firewall DMZ | 10.10.30.254/24 | Routage et filtrage |
| firewall OT | 10.10.20.254/24 | Routage et filtrage |
| dmz | 10.10.30.10/24 | HTTP et client de supervision |
| plc | 10.10.20.10/24 | Serveur Modbus TCP simulé |

Adresses de référence pour une session unique ou une VM indépendante. Sur Docker partagé, allouer des préfixes différents par session. Routes explicites via le firewall ; pas de passerelle de contournement par le bridge Docker. Aucun équipement industriel réel.

## Matrice métier cible (hypothèse pédagogique)

| Source | Destination | Service | Attendu |
|---|---|---|---|
| IT | DMZ | HTTP TCP/80 (démo) | Autorisé |
| DMZ | PLC OT | Modbus TCP/502 | Autorisé |
| IT | PLC OT | Modbus TCP/502 | Bloqué |
| OT | IT | Nouvelles connexions | Bloquées |
| Toutes zones | Autres zones | Flux non nécessaires | Bloqués par défaut |
| Toutes zones | Internet / management réel | Tous | Bloqués hors frontière pédagogique |

Les réponses aux connexions autorisées sont permises par le filtrage stateful. HTTP est volontairement utilisé pour la démonstration ; ce n'est pas une recommandation pour un service réel. Ajouter SSH de maintenance ou HTTPS dans une version ultérieure si le besoin pédagogique le justifie.

## Parcours pédagogique

1. Lire le dossier d'architecture et identifier les zones/conduits.
2. Observer la connectivité initiale et produire une matrice de flux.
3. Analyser les échanges Modbus en lecture et les communications HTTP.
4. Appliquer le filtrage selon la matrice métier.
5. Vérifier les flux positifs et négatifs, relever les preuves.
6. Expliquer le risque résiduel et les limites de la simulation au regard des principes IEC 62443.

## Définition de terminé

Déploiement propre reproductible ; terminal accessible localement ; quatre services sains ; tests automatisés initiaux/corrigés ; absence de routes de contournement ; reset reproductible ; deux sessions sans collision ni accès croisé ; mesure de ressources ; TP/corrigé/quiz relus. La mise en vente est un jalon distinct, soumis à `docs/security/SECURITY.md`.
