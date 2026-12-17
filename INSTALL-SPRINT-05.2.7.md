# Sprint 05.2.7 — Participant Workstation & Web Editor

## Contenu

- Image commune `ghde-terminal:0.2.0-dev` : Ubuntu, terminal web, Vim (vi), Nano et tree, plus un petit éditeur de texte en navigateur.
- Nouveau service HTTP de l'éditeur **dans le même conteneur workstation**, sur le port TCP 7682, avec publication hôte dynamique limitée à 127.0.0.1. Le terminal reste sur 7681. Les deux processus s'exécutent avec le compte non privilégié student. Les contrôles de santé vérifient les deux.
- Le portail participant présente Terminal Linux et Éditeur de code. Le type d'accès editor est déclaré dans le manifeste, et utilise exactement la même passerelle, les mêmes tickets et la même identité de session que les autres applications. Aucun nouveau port LAN à ouvrir.
- Explorateur des dossiers de ~/workspace ; créer fichiers/dossiers, ouvrir jusqu'à 10 documents en onglets, sauvegarder, Ctrl+S, recharger, coloration lexicale C/C++, Rust, Python, JSON, YAML, Shell et JavaScript/TypeScript. Les documents enregistrés sont immédiatement visibles depuis le terminal et dans les prochaines collectes. Pas de CDN ni de dépendance NPM, ni de dépendance Python externe dans la workstation.
- Confinement à ~/workspace : chemins relatifs, rejet des liens symboliques, liens durs et fichiers spéciaux ; API JSON avec garde anti-requête inter-origine, pas d'exécution de code, pas de routes d'administration hôte, pas de CORS. L'authentification participant reste assurée par le portail/passerelle. L'accès direct au port loopback est réservé au poste administrateur local. Le réseau interne d'un lab reste dans les limites déjà documentées ; cette évolution ne rend pas le prototype prêt pour Internet.
- L'éditeur modifie des fichiers texte UTF-8 d'au plus 1 Mio ; coloration simple limitée à 150 000 caractères, pas d'IDE complet, pas de compilation ou de complétion intégrées. Les binaires, les fichiers hors workspace et la suppression/renommage restent à gérer au terminal. Les terminaisons de ligne LF/CRLF uniformes sont préservées ; un fichier à terminaisons mixtes sera normalisé lors d'une modification. Un changement depuis le terminal est détecté par empreinte SHA-256 ; le remplacement est atomique mais ce n'est pas un verrou transactionnel avec un éditeur externe.

## Attention : sauvegardes AVANT extraction

Le patch est cumulatif depuis le hotfix 05.2.1 ; il inclut les correctifs 05.2.2–05.2.6. Il modifie les manifestes et Compose des deux labs. Le hash de configuration change, donc les environnements existants ne sont plus compatibles avec le nouveau Compose. Il faut **recréer les sessions**, après sauvegarde. Ne pas installer le patch pendant une formation en cours. Avant de remplacer les fichiers du projet, suivre ces étapes avec la version actuellement installée :

1. Collecter les workspaces utiles depuis Learning et télécharger les ZIP. Conserver les données de travail hors des conteneurs. Les données propres aux autres services (WebGoat, Juice Shop…) ne sont pas incluses dans cet export. Le reprovisionnement les supprime aussi.
2. Arrêter dashboard et participant-portal. Sauvegarder `runtime/` et les sources locales modifiées. Le ZIP n'écrase pas runtime ni config/deployment.yaml, mais remplace les deux Compose et lab.yaml inclus : réappliquer les modifications locales éventuelles.
3. Depuis la racine du projet, extraire :

       Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2.7-web-editor.zip" -DestinationPath (Get-Location).Path -Force

4. Construire la nouvelle image **avant de reprovisionner**. Le tag 0.2.0-dev est différent de l'ancien, de façon à empêcher le moteur de réutiliser par erreur l'ancienne image.

       docker build -t ghde-terminal:0.2.0-dev .\images\terminal
       docker run --rm --pull=never --entrypoint sh ghde-terminal:0.2.0-dev -c 'command -v vi && command -v vim && command -v nano && command -v tree && test -r /opt/ghde/editor/server.py'

   Les installations apt nécessitent un réseau permettant le téléchargement des paquets Linux. Si le PC est derrière un proxy qui bloque Docker Hub ou apt, construire l'image sur une machine Docker Linux/compatible Docker Desktop ayant accès aux dépôts, puis transférer l'image :

       docker save -o ghde-terminal-0.2.0-dev.tar ghde-terminal:0.2.0-dev
       docker load -i ghde-terminal-0.2.0-dev.tar

   Exécuter save sur la machine de construction et load sur la machine de formation. Ne pas simplement retagger l'ancienne image (elle ne possède pas l'éditeur/les paquets).

5. Vérifier les tests :

       $py = '.\.venv\Scripts\python.exe'
       & $py -m unittest discover -s tests/unit -v

   Les tests spécifiques au filesystem Linux non-root sont ignorés sous Windows ; le serveur d'édition s'exécute dans le conteneur Linux.

6. Redémarrer les deux serveurs avec le même profil, dans deux consoles :

       & .\.venv\Scripts\python.exe -m ghde_labs dashboard --deployment .\config\deployment.local.example.yaml
       & .\.venv\Scripts\python.exe -m ghde_labs participant-portal --deployment .\config\deployment.local.example.yaml

7. Dans Sessions, utiliser **Recreate environment** uniquement pour les participants de test qui doivent migrer. Cette opération détruit et recrée les conteneurs du participant, tout en conservant son identité et les artefacts exportés/stockés. Ne pas l'utiliser avant d'avoir effectué la sauvegarde. Si nécessaire renouveler les invitations. Les sessions NEW doivent simplement être provisionnées. Les sessions utilisant toujours l'ancien Compose ne sont pas receveuses du nouvel éditeur.

## Recette fonctionnelle complète

1. Vérifier la disponibilité des deux cartes Terminal Linux et Éditeur de code dans le portail d'un participant reprovisionné.
2. Ouvrir le terminal et exécuter :

       command -v vi vim nano tree
       tree ~/workspace

3. Ouvrir l'éditeur, naviguer dans projects, créer un dossier TP01, puis un fichier hello.py et saisir :

       print("Bonjour GHDE Labs")

   Enregistrer ; revenir dans le terminal :

       cat ~/workspace/projects/TP01/hello.py
       python3 ~/workspace/projects/TP01/hello.py

4. Modifier hello.py avec Nano ou Vim, recharger dans l'éditeur. Pour tester la garde de concurrence, modifier un fichier ouvert au terminal puis tenter une sauvegarde dans l'éditeur sans recharger : l'éditeur doit signaler que le fichier a changé, sans remplacer la nouvelle version du terminal.
5. Avec le même participant sélectionné, Collect workspace puis Download workspace ZIP : le fichier hello.py apparaît dans le ZIP, sous workspace/projects/TP01/hello.py.
6. Ouvrir les portails de P1 et P2 dans le même navigateur ; s'assurer qu'un fichier créé par P1 n'apparaît pas chez P2. Vérifier aussi l'envoi direct de documents depuis Learning vers exchange et leur lecture dans l'éditeur s'ils sont du texte UTF-8.

## Réutilisation pour les futurs labs

Utiliser l'image commune ghde-terminal:0.2.0-dev dans le service workstation, avec les mappings de ports privés 7681 et 7682 et les entrées de manifeste terminal et editor. Réutiliser le contrat standard de workspace et le contrôle de santé des deux applications. Pas de dépendance à Moodle ; le déploiement LAN utilise le même domaine et la même passerelle existants.

## Validation

Tests de configuration, simulation du cycle de vie, tests HTTP/fichiers exécutés dans un processus Linux non-root, tests de refus des traversées de chemin et liens, de conflit des noms et des sauvegardes, de contrôle d'accès de la passerelle, et test Chromium en conditions de serveur HTTP local : deux portails indépendants, création, onglets, coloration, sauvegarde et refus d'une écriture conflictuelle. Les tests simulent les sessions Docker ; **la construction de l'image et le test réel des conteneurs Docker Desktop restent à effectuer sur le poste du formateur**.
