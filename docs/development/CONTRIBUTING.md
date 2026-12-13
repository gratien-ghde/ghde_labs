# Conventions de développement

- Dépôt Git privé unique au départ (monorepo). Branches courtes `feature/...`, `fix/...`, `docs/...`, fusion après tests. `main` doit rester stable.
- Identifiants catalogue : `GHDE-OT-001`, `GHDE-APPSEC-001`. Versions indépendantes du lab, des images et de la plateforme. Manifeste versionné ; `latest` interdit pour une release validée.
- Documentation pédagogique en français ; identifiants, code, API et messages techniques en anglais par défaut (proposition).
- Bash/Linux pour utilitaires, Python pour logique métier future, Compose pour définition des services. Aucun couplage à WSL dans le cœur.
- Pas de mots de passe, données utilisateurs, images VM, sauvegardes ou captures sensibles dans Git. Utiliser `.env.example` sans valeurs secrètes réelles.
- Chaque changement technique doit inclure son test et une mise à jour des documents pertinents. Tests de segmentation propres au lab ; tests de cycle de vie et isolation dans `tests/`.

## Initialisation locale

```bash
git init -b main
git add .
git commit -m "docs: initialize GHDE-Labs architecture and roadmap"
git switch -c feature/ot001-docker-poc
```

Créer ensuite un projet privé GitLab ou GitHub et associer son URL réelle au dépôt local si souhaité. Aucun dépôt distant n'est créé par cette livraison.

## Commandes cibles (à implémenter)

`ghde lab list`, `ghde session create --lab GHDE-OT-001`, `ghde session start|stop|reset|destroy|inspect <session_id>`. Ce sont des conventions proposées, pas des commandes déjà disponibles.
