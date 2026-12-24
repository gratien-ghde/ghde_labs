# Maintenance de la documentation

## Référence

Documentation et application 05.4.0 (fonctionnel 05.3.6.4.2), version Python 0.3.0.dev0. Inclut les évaluateurs indépendants, la progression et les notes composites. Le contenu décrit le code, les manifestes, les schémas, routes, modules, templates, scripts et tests de la version livrée. La recette réelle sur votre PC et la validation LAN/production restent distinctes. Les ADR antérieurs sont historiques. Aucune table, donnée, API ou image Docker modifiée en 05.4.0. Les anciennes extensions de stockage sont additives. Le modèle conceptuel et la revue sont maintenus avec les diagrammes DOT/Mermaid et les ADR.

## Lire / mettre à jour

Modifier les Markdown dans docs/ (architecture, user-guide, security). Maintenir README, ROADMAP, CHANGELOG et les notes historiques sans réécrire les anciennes décisions. Changer les diagrammes Mermaid (.mmd) ou Graphviz (.dot) de manière cohérente ; les PNG rendus sont intégrés aux guides pour la consultation hors ligne. Les deux formats textuels documentent les mêmes concepts et doivent être maintenus ensemble.

Les liens relatifs permettent de naviguer dans Git. Le point d'entrée docs/html/index.html présente les trois manuels distincts :

- architecture.html : architecture, sécurité, conception du lab, décisions historiques et évolution.
- administrateur-formateur.html : installation, administration, exploitation pédagogique et maintenance.
- participant.html : exclusivement le guide du stagiaire, autonome et distribuable seul.

Chaque manuel HTML contient son CSS, son JS et ses illustrations, sans CDN ni serveur. La recherche interroge uniquement son contenu. Les renvois techniques entre architecture et administration fonctionnent dans le dépôt ; le manuel participant ne contient aucun lien vers les manuels internes. Le bouton Copier peut nécessiter la sélection manuelle en file:// selon le navigateur.

## Régénérer

Les trois HTML et l'index sont versionnés. Pandoc 3.x sur PATH est recommandé pour la régénération, Graphviz dot uniquement si les PNG doivent être régénérés. Ce sont des outils de documentation optionnels, non des dépendances du lab.

Installation Windows (hors venv) :

```powershell
winget install --source winget --exact --id JohnMacFarlane.Pandoc
```

Fermer puis rouvrir PowerShell. Si winget n'est pas disponible, utiliser l'installateur Windows proposé sur https://pandoc.org/installing.html.

Depuis la racine du projet, en PowerShell :

```powershell
$py = '.\.venv\Scripts\python.exe'
pandoc --version
& $py .\scripts\build-docs.py
# si changement des diagrammes et Graphviz installé
& $py .\scripts\build-docs.py --diagrams
Start-Process .\docs\html\index.html
```

Sous Linux : python3 scripts/build-docs.py. Le script calcule la racine depuis son emplacement, sans serveur. Vérifier la présence de Pandoc avant. Les sources Mermaid ne nécessitent aucune dépendance front-end ; les PNG Graphviz évitent une dépendance réseau à un moteur Mermaid.

## Règles à chaque sprint

1. Mettre à jour la documentation des composants impactés et préciser la version de référence.
2. Séparer état actuel et prévision. Ne pas promettre un comportement non testé.
3. Vérifier les exemples contre la CLI et les routes, les chemins et les schemas.
4. Mettre à jour les diagrammes si une frontière, relation ou transition change.
5. Régénérer HTML, ouvrir le fichier avec navigateur hors ligne, tester navigation/recherche et commandes.
6. Ajouter les fichiers modifiés dans le commit du sprint ; ne jamais y mettre runtime, données de stagiaires, secrets, invitations ou sauvegardes.
