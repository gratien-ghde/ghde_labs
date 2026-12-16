# Changelog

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
