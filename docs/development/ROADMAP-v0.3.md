# GHDE-Labs — revised roadmap v0.3

This document supersedes the order of the original root ROADMAP.md. Review and merge into the root document when the local changes have been checked. Existing commercial/security gates remain mandatory.

## Sprint 01 — Terminal Web
- [x] Git initialized (user report)
- [x] Docker available (user report)
- [x] ttyd terminal built and accessed as student
- [x] Idle resource measurements provided
- [ ] Confirm healthcheck and record/commit locally

## Sprint 02 — Core
- [x] Model participant/group/lab/session
- [x] Validate participant JSON and YAML manifests
- [x] Catalog Manager and Participant Manager
- [x] SQLite persistence and atomic additive imports
- [x] Backend Protocol definition (no implementation)
- [x] Unit tests and CLI smoke tests in delivery environment
- [ ] Validate installation and tests on Windows
- [ ] Review and commit locally

## Sprint 03 — Docker backend
- [ ] Implement session manager and Compose per session
- [ ] Allocate ports and nonoverlapping networks
- [ ] Implement lifecycle, inspect and health checks
- [ ] Handle rollback, orphan resources, concurrency and state reconciliation
- [ ] Test independent sessions and scoped reset/destroy

## Sprint 04 — AppSec migration
- [ ] Rebuild V2.4 AppSec Compose with pinned images
- [ ] Migrate Juice Shop, WebGoat/WebWolf and accounts
- [ ] Migrate progress tracking and optional CTFd
- [ ] Verify V2.4 functional parity and JSON group deployment

## Sprint 05 — Dashboard
- [ ] Generic catalog, participants, sessions and actions
- [ ] Lab-specific tracking adapters and exports
- [ ] Operator authentication and role checks

## Sprint 06 — OT-001
- [ ] IT/DMZ/OT networks, explicit routes and bypass tests
- [ ] Firewall nftables, DMZ service and simulated Modbus PLC
- [ ] Initial/solution scenarios, exercises, validation and pilots
- [ ] Deploy through the existing core without changing its participant logic

## Sprint 07 — Security and access
- [ ] HTTPS/WebSocket gateway, per-session authentication and authorization
- [ ] Quotas, expiry, revocation, resource caps and egress controls
- [ ] Test cross-session access, privilege boundaries and restore

## Sprint 08 — Proxmox
- [ ] Linux template with Docker; linked clones
- [ ] Backend adapter and restricted token; isolation enforced outside VMs
- [ ] Validate lifecycle, load, backup and recovery

## Sprint 09 — Moodle and commercial release
- [ ] Backup and stage Moodle upgrade; LTI 1.3 and entitlement checks
- [ ] Courses, assessments, payment and full participant journey
- [ ] Dedicated hosting, TLS, monitoring and incident procedures
- [ ] License, privacy, terms, pricing and pilot acceptance
- [ ] All security and load gates passed before release (otherwise NO GO)
