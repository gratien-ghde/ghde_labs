# GHDE-Labs

**Version documentaire :** 0.1.0-draft | **Date :** 13 décembre 2026 | **Statut :** initialisation

Plateforme GHDE Formation de travaux pratiques en cybersécurité, destinée aux formations encadrées et, après validation de sécurité, à la vente de labs autonomes via Moodle.

## Objectifs

- Réutiliser les acquis de GHDE Cyber Lab V2.4 sans modifier l'archive historique.
- Développer des labs Docker reproductibles, indépendants du système hôte.
- Séparer le contenu pédagogique, les images, le cycle de vie des sessions et l'intégration Moodle.
- Développer localement avec Docker ; valider ensuite le backend Proxmox pour l'offre publique.

## Catalogue initial

| ID | Intitulé | État |
|---|---|---|
| GHDE-OT-001 | Segmentation des réseaux IT/DMZ/OT | Priorité : à construire |
| GHDE-APPSEC-001 | Secure Development (Juice Shop, WebGoat/WebWolf) | V2.4 existante ; migration à qualifier |

## Démarrage du projet (pas encore du lab)

Le dépôt initial contient uniquement la documentation, les conventions et les répertoires réservés. Aucun moteur de session ni scénario Docker opérationnel n'est livré à ce stade. Ne pas exposer l'ancien lab sur Internet.

1. Initialiser Git dans ce répertoire et créer le commit documentaire.
2. Conserver la V2.4 dans une archive privée hors de ce dépôt ; vérifier son empreinte et sa capacité de redémarrage.
3. Vérifier `docker version`, `docker compose version` et `docker context ls` sur le poste de développement.
4. Suivre le jalon M0 puis M1 de [ROADMAP.md](ROADMAP.md).

## Documentation

- [Architecture générale et arborescence](docs/architecture/ARCHITECTURE.md)
- [Décisions d'architecture](docs/architecture/ADR-0001.md)
- [Analyse et plan de migration V2.4](docs/migration/V2.4.md)
- [Sécurité et conditions d'ouverture commerciale](docs/security/SECURITY.md)
- [Conventions de développement et Git](docs/development/CONTRIBUTING.md)
- [Contrat de session](docs/architecture/SESSION-CONTRACT.md)
- [Spécification du lab OT-001](labs/GHDE-OT-001/README.md)
- [Checklist complète](ROADMAP.md)

## Hors périmètre initial

Kubernetes, Guacamole, Kali, OPNsense, interface graphique, mise à niveau Moodle et paiement ne sont pas des prérequis du prototype Docker. Moodle demeure sur son serveur existant. Proxmox n'est pas abandonné : il est réservé au jalon d'isolation publique.

Dépôt privé recommandé. Droits de redistribution et licences des composants tiers à vérifier avant vente. Aucune licence open source n'est attribuée au code GHDE à ce stade.
