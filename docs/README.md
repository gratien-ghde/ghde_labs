# Documentation GHDE-Labs

**Référence : Sprint 05.4.0 (consolidation documentaire et libellés ; fonctionnement 05.3.6.4.2).** Package Python : `0.3.0.dev0`. Date de référence : 23 décembre 2026.

Cette documentation décrit l'archive de référence fournie par GHDE Formation, pas une architecture de production hypothétique. Les guides sont utilisables hors Moodle. Le prototype est réservé à un environnement maîtrisé.

**Complément 05.4.1 :** [description pédagogique et contrat YAML](architecture/PEDAGOGY.md), [installation et recette](../INSTALL-SPRINT-05.4.1.md). Les manuels HTML restent à la version 05.4.0 en attendant la revue finale.

**Complément 05.4.2.3 :** [transferts participant](architecture/WORKSPACE-TRANSFER.md), [installation et recette](../INSTALL-SPRINT-05.4.2.3.md).

**Complément 05.4.2.2 :** [nav latérale du portail participant et guide](user-guide/PARTICIPANT-GUIDE.md), [installation et recette](../INSTALL-SPRINT-05.4.2.2.md).

**Complément 05.4.2.1 :** [contrat générique](architecture/EVALUATOR-WORKSPACE.md), [installation cumulative](../INSTALL-SPRINT-05.4.2.1.md).

**Complément 05.4.2 :** [politique d’évaluation et contrat YAML](architecture/EVALUATION-POLICY.md), [installation et recette](../INSTALL-SPRINT-05.4.2.md).

## Choisir un manuel HTML

Chaque document a son propre sommaire, sa recherche et ses contenus intégrés.

| Manuel | Fichier HTML | Destinataire |
|---|---|---|
| Architecture technique | [architecture.html](html/architecture.html) | Développeur, architecte, concepteur de lab |
| Administration et formation | [administrateur-formateur.html](html/administrateur-formateur.html) | Administrateur et formateur |
| Utilisation des labs | [participant.html](html/participant.html) | Participant |

Ouvrir [index.html](html/index.html) pour choisir un manuel. Le fichier participant.html peut être partagé seul : pas de liens vers les manuels internes, ni de dépendance à leurs fichiers. Les autres manuels restent reliés entre eux lorsque nécessaire.

## Architecture technique

- [Architecture générale et état réel](architecture/ARCHITECTURE.md)
- [Modèle conceptuel et vocabulaire normatif](architecture/DOMAIN-MODEL.md)
- [Contrats YAML : rôles, champs, liens et versionnement](architecture/YAML-CONTRACTS.md)
- [Revue de conception et recette](architecture/ARCHITECTURE-REVIEW.md)
- [ADR-0005 : frontières du modèle](architecture/ADR-0005.md)
- [Composants et interfaces](architecture/COMPONENTS.md)
- [Modèle de données et persistance](architecture/DATA-MODEL.md)
- [Contrat et cycle de vie des sessions](architecture/SESSION-CONTRACT.md)
- [Architecture réseau et accès](architecture/NETWORK-ARCHITECTURE.md)
- [Architecture pédagogique et extensibilité](architecture/EXTENSIBILITY.md)
- [Inventaire API et CLI](architecture/INTERFACES.md)
- [Sécurité et limites de commercialisation](security/SECURITY.md)
- [Conception d'un lab](user-guide/LAB-DESIGN-GUIDE.md)

## Manuel administrateur et formateur

- [Installation et démarrage](user-guide/INSTALLATION.md)
- [Manuel formateur](user-guide/TRAINER-GUIDE.md)
- [Maintenance et sauvegarde](user-guide/MAINTENANCE.md)
- [Diagnostic et recette](user-guide/TROUBLESHOOTING.md)

## Manuel participant

- [Manuel participant](user-guide/PARTICIPANT-GUIDE.md)

## Maintenance de la documentation

Les fichiers Markdown sont les sources versionnées. Ouvrir `docs/html/index.html` pour accéder aux trois manuels indépendants. Voir [génération et validation](development/DOCUMENTATION.md). Les ADR et les notes de sprint existants sont conservés comme historique : lorsqu'ils décrivent un projet futur ou une ancienne implémentation, la présente référence prime.

