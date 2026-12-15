# Sprint 04.1 — migration du runtime Secure Development V2.4

Priorité réordonnée : migration du runtime AppSec avant les écrans de gestion des groupes et sessions. Le catalogue du Sprint 03.5.2 détecte automatiquement le Compose ajouté. Aucun changement dans le Core, le dashboard, la base SQLite ou le backend Docker.

Source de migration : archive GHDE_Cyber_Lab_V2_4_Clean_From_Scratch(1).zip, `scripts/common.sh` (références d'images, ports, `create_or_start_student`) et `.ghde-lab.conf.example` (TZ). Les anciens scripts ne sont pas installés : le nouveau moteur gère déjà les réseaux, ports et cycles de vie. Voir `labs/GHDE-APPSEC-001/README.md` pour la procédure et les limites.

Le test de Compose absent est maintenu dans deux suites via suppression du fichier dans leurs répertoires temporaires uniquement. Trois nouveaux tests couvrent le contrat AppSec. Validation : 70 tests réussis sous Linux avec simulateur Docker ; pas de démon Docker disponible pour la recette réelle.
