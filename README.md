# GHDE-Labs

**Package :** 0.3.0.dev0 • **Référence fonctionnelle :** Sprint 05.3.5.2 • **Documentation :** 05.3.5.2 (21 décembre 2026).

Plateforme de travaux pratiques de GHDE Formation : catalogue, environnements Docker individuels, portail participant, espace de travail, collecte des livrables et progression pédagogique. Fonctionne indépendamment de Moodle. Prototype local/formation maîtrisée ; **non destiné à une exposition publique**.

## Démarrage rapide (Windows)

Depuis la racine du projet, Python et Docker Desktop installés, moteur Docker démarré :

```powershell
# Administrateur / formateur
.\install-trainer.ps1 -PrepareLabs GHDE-APPSEC-001

# OU concepteur de lab (dépendances de test et tests)
.\install-designer.ps1 -PrepareLabs GHDE-APPSEC-001
```

Choisir le script correspondant au poste, pas les deux. Les images ne sont préparées que si -PrepareLabs est indiqué. L'ancienne méthode manuelle reste disponible :

```powershell
py -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e ".[test]"
& $py -m ghde_labs catalog list
& $py -m ghde_labs lab prepare GHDE-APPSEC-001
```

Démarrer les deux serveurs dans deux fenêtres PowerShell :

```powershell
.\start-dashboard.ps1
```

```powershell
.\start-participant-portal.ps1
```

Dashboard local : http://127.0.0.1:8765/ ; portail : http://localhost:8766/participant/ (invitation individuelle). Le profil local avec passerelle est le défaut des scripts. Pour le détail, images hors ligne, réseau et tests, lire [Installation](docs/user-guide/INSTALLATION.md).

## Catalogue

| Lab | État | Environnement actuel |
|---|---|---|
| GHDE-APPSEC-001 — Secure Development | development | Workstation + Juice Shop + WebGoat/WebWolf |
| GHDE-OT-001 — Segmentation IT/OT | planned | Workstation ; topologie industrielle à développer |

La progression Juice Shop reste distincte de la notation. Depuis 05.3.5.2, Learning permet de calculer une note en pourcentage à partir d’une collecte officielle, de la valider et de la publier individuellement. Les règles sont définies dans `labs/GHDE-APPSEC-001/evaluation.yaml`, personnalisables au catalogue et par affectation. La collecte WebGoat a été retirée ; WebGoat et WebWolf restent disponibles. Aucun connecteur Moodle, évaluateur de code ou de fichiers/configurations n’est livré.

## Documentation

- [Index Markdown](docs/README.md)
- [Architecture actuelle](docs/architecture/ARCHITECTURE.md)
- [Guide formateur](docs/user-guide/TRAINER-GUIDE.md)
- [Guide participant](docs/user-guide/PARTICIPANT-GUIDE.md)
- [Concevoir un lab](docs/user-guide/LAB-DESIGN-GUIDE.md)
- [Sécurité](docs/security/SECURITY.md)
- [Accueil des manuels HTML](docs/html/index.html)
  - [Architecture technique](docs/html/architecture.html)
  - [Manuel administrateur et formateur](docs/html/administrateur-formateur.html)
  - [Manuel participant](docs/html/participant.html) — distribuable seul.
- [Roadmap](ROADMAP.md) et [Changelog](CHANGELOG.md)

Les ADR et notes de sprints précédents restent dans docs/ et constituent l'historique. La baseline documentaire décrit l'état réel du code. Les fichiers Markdown sont à maintenir et le portail HTML à régénérer après les mises à jour.

## Tests

```powershell
& $py -m unittest discover -s tests/unit -v
node tests/js/test_messaging.cjs
```

La commande Node est facultative. Pour les vérifications Docker/navigateur, suivre [la recette utilisateur](docs/user-guide/TROUBLESHOOTING.md).

## Données

Ne pas versionner runtime, la DB, les artefacts, les clés ni les invitations. Les sessions Docker sont distinctes de la persistance pédagogique. Collecter/exporter avant toute recréation/destruction. Voir [Maintenance](docs/user-guide/MAINTENANCE.md).
