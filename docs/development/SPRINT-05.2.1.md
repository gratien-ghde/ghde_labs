# Sprint 05.2.1 — Workspace Standardization & Correction Release

## Decisions

- Standard participant workspace: `/home/student/workspace/{exercises,projects,exchange,livrable}`.
- Resources are stored per lab in `labs/<LAB_ID>/ressources/` and mounted read-only at `/opt/ressources` on the workstation only.
- Reference corrections are stored per lab in `labs/<LAB_ID>/correction/`. They are never bind-mounted into participant containers.
- Explicit trainer release copies selected regular files to `/opt/correction/` in one owned participant workstation. The destination is root-owned and readable, not writable, by `student`.
- `exchange` remains the participant-visible location for trainer feedback and other exchanges; `livrable` is the participant's final delivery area.
- A single recursive `directory` collector on `/home/student/workspace` captures arbitrary participant-created subdirectories and files.
- Correction releases are append-only audit records in the independent learning store. Schema v1 migrates additively to v2.

## Implementation

- Terminal image: startup entrypoint ensures the workspace directories exist; image creates protected `/opt/ressources` and `/opt/correction` roots and exports `GHDE_*` paths.
- Compose: AppSec and OT workstation services mount only their lab `ressources/` directory read-only.
- Docker backend: narrowly permits that one bind mount; other host binds remain refused.
- Learning manifest: new `APPSEC-WORKSPACE-DEMO` and OT workspace collector declarations.
- Correction release service: flat-file enumeration, portable-name and symlink checks, size limits, source hashing, explicit session/group target, fixed destination, Docker ownership/config/state checks, per-file partial results, and pre-created pending audit records.
- CLI: `correction-list`, `correction-release`, `correction-history`.

## Acceptance

- Existing 05.1/05.2 learning data and collection behavior remain intact.
- Workspace creation is idempotent and uses the same layout for AppSec and OT workstation images.
- Resources are read-only and correction sources are not mounted.
- The whole workspace can be collected in one directory artifact.
- A trainer can publish all or selected corrections to one participant or a group/lab.
- A participant cannot see corrections before release; published files are readable under `/opt/correction`.
- Wrong project/container ownership, Compose drift, unsupported state, unsafe source entries and invalid targets fail closed.
- Every target has a pending record before copying and a final published/partial/failed audit outcome.

## Test status

- 21 new unit tests cover correction inventory, individual/group release, stopped containers, audit, partial failure, unsafe paths, DB migration and read-only resource bind validation.
- Full suite: 208 unit tests passed under Python 3.13.5. The test runner process remained alive after printing the successful unittest summary because of existing asynchronous server test threads; the suite itself reported `OK`.
- Docker Desktop image build and live copy acceptance must still be run on the Windows development PC.
