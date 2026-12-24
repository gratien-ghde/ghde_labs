# GHDE-Labs

**Package :** 0.3.0.dev0 • **Référence :** Sprint 05.4.2.1 • **Documentation :** 05.4.0 (23 décembre 2026).

**Gate d’architecture :** [modèle conceptuel](docs/architecture/DOMAIN-MODEL.md), [revue de conception](docs/architecture/ARCHITECTURE-REVIEW.md), [installation et recette](INSTALL-SPRINT-05.4.0.md). Le sprint 05.4.1 ajoute le [contrat des activités pédagogiques](docs/architecture/PEDAGOGY.md) et sa [recette](INSTALL-SPRINT-05.4.1.md). Le sprint 05.4.2 ajoute le [contrat de politique d’évaluation](docs/architecture/EVALUATION-POLICY.md) et sa [recette](INSTALL-SPRINT-05.4.2.md), sans activer le parcours autonome. Le sprint 05.4.2.1 ajoute le [contrat générique des évaluateurs](docs/architecture/EVALUATOR-WORKSPACE.md) et son [installation cumulative](INSTALL-SPRINT-05.4.2.1.md). Moodle reste reporté à la revue finale.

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

### Évaluation manuelle (05.3.5.4)

La grille exemple de GHDE-OT-001 est définie dans `labs/GHDE-OT-001/evaluation.yaml`. Dans le catalogue ou par participant, modifier les critères, maxima et seuil, importer/exporter une grille JSON. Dans Learning, ouvrir Grade manually, saisir les points et commentaires, associer éventuellement des artefacts collectés, enregistrer le brouillon puis Validate result et Publish result. Le moteur ne lance aucun collecteur et ne requiert pas une session RUNNING. Les archives conservent les résultats et preuves ; les brouillons restent privés. Voir [installation du sprint](INSTALL-SPRINT-05.3.5.4.md).


### Plusieurs évaluateurs par lab (05.3.5.5)

Le manifeste V2 déclare une liste `evaluations` et les identifiants sélectionnés par défaut dans `default_evaluation_ids`. Les anciens manifestes V1 restent valides. APPSEC propose Juice Shop (défaut conservé) et une évaluation manuelle générique. Dans Groups & participants ou Learning, **Assign evaluators** permet de choisir aucun, un ou plusieurs évaluateurs pour une affectation ; configurer chaque barème séparément. Retirer un évaluateur préserve les résultats historiques. Le portail présente la dernière publication de chaque instance et son historique. La note composite du lab est disponible depuis 05.3.6.

### Titre, archives et sections repliables (05.3.5.5.1)

Le champ Evaluation title personnalise la grille manuelle dans le catalogue ou par participant. Learning permet d’exporter/réimporter une archive ZIP complète et d’exporter séparément les historiques d’évaluation en JSON. Les sections Workspace files, Collected artifacts et Recent operations sont repliables. Voir [installation et recette](INSTALL-SPRINT-05.3.5.5.1.md).


### Dossier pédagogique hors ligne (05.3.5.6)

Dans Learning archive, sélectionner les participants et les catégories à exporter : workspace, ressources, corrigés, historique intégral des évaluations et artefacts. Extraire le ZIP puis ouvrir `index.html`. Les rapports par participant et les synthèses CSV/JSON ne nécessitent aucun serveur. Le dossier pédagogique ne constitue pas un ZIP de restauration : Technical backup / restore conserve l’export et l’import V1. Voir [installation et recette](INSTALL-SPRINT-05.3.5.6.md).

### Progression composite (05.3.5.7)

Dans Learning, **Composite progress** affiche les évaluateurs affectés à chaque participant et leur progression. **Configure weights** modifie les poids relatifs par affectation (1 partout par défaut). Ce réglage ne change pas les barèmes, seuils ou notes publiées. Le portail affiche la même composition et actualise Juice Shop en direct ; la vue formateur et l'archive utilisent les observations enregistrées. Aucun résultat manuel non publié n'est communiqué, sauf le nombre de critères déjà évalués. Voir [installation et recette](INSTALL-SPRINT-05.3.5.7.md).

### Brouillons manuels partiels (05.3.5.7.1)

Dans **Grade manually / Edit draft**, cocher **Criterion assessed** uniquement pour les critères évalués. Une case décochée conserve un critère non évalué, sans points ; une case cochée requiert une note, zéro compris. **Save draft** sauvegarde la progression partielle. Les notes historiques ne sont pas modifiées ; les anciens brouillons peuvent être rectifiés en décochant les critères non traités.

### Publications intermédiaires (05.3.5.7.3)

Une grille manuelle partiellement ou entièrement évaluée peut être partagée avec **Publish partial result** après sauvegarde. La note provisoire est la somme des points obtenus divisée par le maximum de tous les critères affectés dans la grille de cette évaluation (exemple : 10/100 = 10 %). Les critères en attente n'ont pas de note et restent explicitement non évalués ; aucune décision de réussite n'est calculée. La note est séparée de `score_percent`. **Continue evaluation** reprend les points, commentaires et preuves d'une publication intermédiaire dans une nouvelle révision. La grille du participant constitue l'unique barème ; pour retirer un critère, utiliser **Configure evaluation** (nouvelle version, résultats historiques conservés). Une grille intégralement évaluée peut rester provisoire pour permettre une amélioration ; à la clôture seulement, utiliser **Validate final result**, puis **Publish final result**. Voir [installation et recette](INSTALL-SPRINT-05.3.5.7.3.md).

### Cartes des évaluateurs (05.3.5.8)

Dans Learning > Participant history, Composite progress précède Evaluation. Chaque carte regroupe sa progression, ses commandes et son historique. Juice Shop comporte **Show / Hide challenges**, **Collect Juice Shop**, **Configure challenges** (objectifs affectés) et **Configure evaluation** (barème). Les résultats historiques sont regroupés par identifiant d’évaluateur, sans changement de données ou de contrat API. Les collectes de groupe restent disponibles. Voir [installation et recette](INSTALL-SPRINT-05.3.5.8.md).

### Note composite du lab (05.3.6)

Dans Learning, **Composite evaluation** et **Configure grade weights** permettent de combiner les notes publiées des évaluateurs affectés. Les poids sont propres à chaque participant, distincts des poids de progression et égaux par défaut. Une publication partielle utilise le barème total ; les résultats encore attendus restent sans note tout en conservant leur poids. Exemple : Juice Shop à 80 % définitif (poids 60) et grille manuelle en attente (poids 40) donnent une note provisoire de 48 %. Avec une grille définitive à 70 %, la note globale définitive est 76 %. Aucun brouillon ne contribue au calcul. Le portail présente la même note et le statut de chaque composante. Le dossier pédagogique exporte la synthèse HTML, JSON et CSV. Les sauvegardes techniques V2 conservent les révisions de pondération ; V3 ajoute les marqueurs de publication intermédiaire pour les évaluations complètes, automatiques ou manuelles. V1 et V2 restent importables. Aucun connecteur Moodle ni seuil composite n'est ajouté. Voir [installation et recette](INSTALL-SPRINT-05.3.6.md).

### Finalisation des évaluations automatiques (05.3.6.1)

Dans la carte Juice Shop de Learning, **Evaluate** calcule un score provisoire. **Publish partial result** publie un instantané intermédiaire avec feedback, sans validation finale ni décision de réussite. Les challenges non résolus contribuent à zéro ; un score de 0 % ou 100 % peut également être publié provisoirement. Répéter Evaluate avant chaque nouvelle publication. À la clôture pédagogique, utiliser **Validate final result**, puis **Publish final result**, même si tous les challenges ne sont pas résolus. Une publication intermédiaire ne peut être modifiée en place.

Le portail participant et la note composite distinguent les publications intermédiaires et finales ; une note globale n'est définitive que lorsque les évaluateurs de poids positif disposent tous d'une publication finale applicable. Les publications finales antérieures restent définitives jusqu'à une nouvelle publication. Le backup technique V3 conserve les marqueurs intermédiaires. V1/V2 restent importables. Aucun déclencheur autonome, ni export Moodle à ce stade. Voir [installation et recette](INSTALL-SPRINT-05.3.6.1.md).

### Demandes d'évaluation et de réévaluation (05.3.6.3)

Le portail participant présente les critères des évaluateurs manuels attribués, même avant la première publication. Le participant peut choisir les critères, préciser son travail et joindre facultativement une nouvelle capture standard de son workspace. L'onglet Learning affiche une file transversale et un compteur de demandes ouvertes. Le formateur ouvre la grille existante depuis la demande, publie un nouveau résultat partiel ou final puis clôture la demande. Les demandes, corrections, notes et progression restent indépendantes. Les captures remises sont conservées et protégées contre la suppression. Voir [installation et recette](INSTALL-SPRINT-05.3.6.3.md).

### Grilles complètes publiées provisoirement (05.3.6.2)

Le formateur peut publier une évaluation manuelle avec **Publish partial result** même lorsque tous les critères ont été notés. Le participant conserve la possibilité d'améliorer son travail. **Continue evaluation** reprend les points, commentaires et références d'artefacts de la publication actuelle dans un nouveau brouillon ; une nouvelle publication ne remplace jamais l'historique. La note peut être provisoire à 0 % comme à 100 %, et la progression des critères peut être à 100 % indépendamment de la finalisation. Les actions **Publish partial result**, **Validate final result** et **Publish final result** sont directement accessibles dans la carte de l'évaluateur manuel. Les nouvelles publications manuelles complètes provisoires utilisent le marqueur existant et le backup V3 (import de ces marqueurs manuels à partir de 05.3.6.2). Voir [installation et recette](INSTALL-SPRINT-05.3.6.2.md).

### Navigation Learning (05.3.6.4)

Les sous-menus Eval requests, Progress, Evaluation, Artifacts et Archives partagent le contexte groupe/lab/participant. Les cibles des opérations collectives restent les sessions cochées dans Action targets ; ouvrir un détail ne modifie pas cette sélection. Les API, les workflows et les données restent inchangés.
