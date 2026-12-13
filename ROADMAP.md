# ROADMAP — GHDE-Labs

Version 0.1.0-draft — 13 décembre 2026. Docker-first, OT-001 prioritaire. Les jalons sont séquentiels par défaut ; la documentation pédagogique peut avancer en parallèle. Pas de dates de livraison imposées. Seule l’analyse statique V2.4 et l’initialisation documentaire ont été réalisées dans cette livraison.

## M0 — Initialisation et référence V2.4

**Livrable :** Documentation et baseline.

- [ ] Valider la structure du dépôt et les décisions d’architecture
- [ ] Initialiser le dépôt Git privé
- [ ] Archiver la V2.4 originale et enregistrer son SHA-256
- [ ] Vérifier Docker Engine, Compose et contexte actif
- [ ] Exécuter une recette de référence AppSec en environnement privé et noter les résultats
- [ ] Identifier les ressources et scripts à reprendre

## M1 — Prototype OT Docker local

**Livrable :** Un lab technique fonctionnel.

- [ ] Reprendre et tester l’image terminal ttyd Ubuntu existante
- [ ] Ajouter les outils réseau nécessaires (Tshark, Tcpdump, iproute2, client Modbus)
- [ ] Définir l’accès terminal local et les privilèges minimaux
- [ ] Créer les images firewall nftables, DMZ et PLC simulé
- [ ] Créer compose.yaml et épingler les versions
- [ ] Configurer trois réseaux pédagogiques et les routes explicites
- [ ] Empêcher le contournement via le réseau d’accès ou les bridges
- [ ] Créer les scénarios initial et corrigé
- [ ] Tester les flux et la réinitialisation
- [ ] Mesurer CPU, RAM et disque

## M2 — Sessions locales

**Livrable :** Deux sessions indépendantes.

- [ ] Définir les identifiants et labels de session
- [ ] Créer un allocateur de réseaux non chevauchants et paramétrer les TP
- [ ] Créer la CLI minimale et le backend Docker
- [ ] Implémenter provision/start/stop/reset/destroy/inspect
- [ ] Gérer la santé, les erreurs, le rollback et les orphelins
- [ ] Appliquer limites de ressources
- [ ] Tester deux sessions et les accès croisés
- [ ] Mesurer performances à froid, à chaud et en concurrence

## M3 — Produit pédagogique

**Livrable :** TP validé par pilotes.

- [ ] Définir public, objectifs et prérequis
- [ ] Rédiger scénario, consignes, indices et corrigés
- [ ] Créer les preuves de validation et quiz
- [ ] Créer une fiche produit et une attestation adaptée
- [ ] Faire tester le TP par des pilotes en environnement contrôlé
- [ ] Corriger les retours et versionner la release du lab

## M4 — Services et accès

**Livrable :** Plan de contrôle et terminal sécurisé.

- [ ] Formaliser les API et le stockage durable
- [ ] Développer le Lab Manager et la gestion des droits
- [ ] Configurer passerelle HTTPS/WebSocket avec accès par session
- [ ] Sécuriser le dashboard formateur
- [ ] Implémenter quotas, expiration et révocation
- [ ] Tester accès direct, accès croisés et reprise après panne
- [ ] Migrer les composants AppSec utiles sans régression (non bloquant pour OT)

## M5 — Backend Proxmox

**Livrable :** Isolation de production validée.

- [ ] Préparer une VM Linux de référence et y déployer le même Compose
- [ ] Créer un template et tester linked clones
- [ ] Implémenter backend Proxmox avec jeton limité
- [ ] Isoler réseaux de VM et accès gateway ; filtrer hors VM
- [ ] Tester deux VM avec adresses pédagogiques identiques
- [ ] Tester cycle de vie, suppression et restauration
- [ ] Mesurer densité de sessions et ressources

## M6 — Moodle

**Livrable :** Parcours d’achat en préproduction.

- [ ] Inventorier Moodle/PHP/plugins et sauvegarder base, fichiers et moodledata
- [ ] Mettre à jour une copie de préproduction si nécessaire
- [ ] Créer cours OT-001 et activités
- [ ] Intégrer LTI 1.3 et vérifier identité/droits
- [ ] Configurer accès, paiement et échéances
- [ ] Tester achat, lancement, arrêt, reset et expiration
- [ ] Valider le suivi pédagogique et l’assistance

## M7 — Recette et commercialisation

**Livrable :** GO/NO GO formalisé.

- [ ] Dimensionner et choisir le serveur dédié après mesures
- [ ] Installer Proxmox et services en production
- [ ] Configurer TLS, supervision et sauvegardes externes
- [ ] Exécuter intégralement la checklist SECURITY.md
- [ ] Tester charge, restauration et incident
- [ ] Valider licences, RGPD, CGV, prix et quotas
- [ ] Réaliser une recette avec pilotes
- [ ] Publier OT-001 seulement après validation GO
- [ ] Planifier maintenance et évolution du catalogue

## Règles de passage

M1 : quatre services et flux validés. M2 : deux sessions sans collision. M3 : pilote pédagogique. M4 : accès authentifiés. M5 : isolation indépendante du lab. M6 : parcours complet. M7 : tous les critères bloquants de sécurité démontrés, sinon NO GO.

**Prochaine action :** valider M0 puis reprendre le terminal existant, sans créer de VM supplémentaire ni modifier Moodle.
