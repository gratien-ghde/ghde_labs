# Sprint 05.2.6 — Collecte pendant l'utilisation du portail et échanges directs

Patch cumulatif depuis le hotfix 05.2.1, comprenant les versions 05.2.2 à 05.2.5. Peut être décompressé directement sur le projet installé en 05.2.5. Aucun changement de schéma SQLite, d'image Docker, de Compose ou de configuration. Ne contient pas de données runtime.

## Correctifs

- Les inspections Docker en lecture seule du portail et de la passerelle ne prennent plus le verrou exclusif de cycle de vie. Une inspection ne retourne aucun lien si l'état ou les ressources persistés changent pendant la lecture. Les vraies opérations de cycle de vie, les collectes, la publication de corrections et l'envoi de documents restent sérialisés. Ne pas supprimer operations.sqlite3 ; le verrou SQLite est libéré à la fermeture de sa connexion.
- En cas d'échec de verrouillage d'une nouvelle capture, le motif est enregistré dans son historique. L'export refuse une dernière capture incomplète au lieu de choisir silencieusement une ancienne capture. Un échec réel de cycle de vie concurrent reste possible : attendre sa fin puis relancer.
- Une fois la collecte terminée, la capture d'un seul participant sélectionne automatiquement son historique. Latest workspace capture affiche le numéro, la date, le nombre de fichiers et dossiers, la taille, l'identifiant du conteneur lorsqu'il est disponible et jusqu'à 100 noms de fichier par racine. Les fichiers de 0 octet sont comptés. Un workspace vide est explicitement signalé. Les artefacts historiques restent disponibles, triés par date.
- Le ZIP direct contient le workspace et les ressources standard du dernier instantané complet, avec les compteurs dans manifest.json. Il ne contient pas automatiquement un corrigé. Les deux racines sont capturées successivement, pas atomiquement.
- Send documents écrit directement dans ~/workspace/exchange/. L'ID de livraison reste dans l'audit, pas dans un dossier visible. L'écriture se fait en tant que student, avec vérification SHA-256 avant la création du nom définitif. Un nom déjà présent (y compris une variante de casse ou Unicode) est refusé pour éviter d'écraser le travail d'un participant. Renommer puis renvoyer en cas de conflit. Les anciens dossiers delivery-* restent inchangés. Si un incident concurrent survient pendant un lot, les fichiers déjà confirmés peuvent rester présents : vérifier le résultat avant de renvoyer.

## Installation PowerShell

Arrêter le dashboard et le portail participant avec Ctrl+C dans leurs consoles. Sauvegarder le code local modifié et le dossier runtime avant mise à jour. Laisser tourner Docker et les conteneurs.

Depuis la racine du projet :

    Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2.6-workspace-exchange.zip" -DestinationPath (Get-Location).Path -Force
    $py = '.\.venv\Scripts\python.exe'
    & $py -m unittest discover -s tests/unit -v

Ne pas effectuer destroy, reset, rebuild ou reprovision. Redémarrer dans deux consoles, avec le même profil de déploiement :

    & .\.venv\Scripts\python.exe -m ghde_labs dashboard --deployment .\config\deployment.local.example.yaml

    & .\.venv\Scripts\python.exe -m ghde_labs participant-portal --deployment .\config\deployment.local.example.yaml

Si 05.2.5 n'était pas déjà installée, renouveler les invitations déjà consommées (voir INSTALL-SPRINT-05.2.5.md). Recharger le dashboard.

## Recette fonctionnelle

1. Dans le portail P1, ouvrir le terminal et créer des fichiers de test :

       hostname
       mkdir -p ~/workspace/livrable ~/workspace/projects/TP01/src
       printf 'Rapport P1\n' > ~/workspace/livrable/recette-p1.txt
       printf 'Projet P1\n' > ~/workspace/projects/TP01/src/recette-p1.txt
       find ~/workspace -type f

2. Sans fermer le portail ni le terminal, dans Learning sélectionner le groupe/lab et cocher seulement P1. Cliquer Collect workspace, confirmer, attendre la fin. Recent operations doit afficher collected, avec le nombre de fichiers du workspace, sa taille et son conteneur. Latest workspace capture doit afficher les deux noms créés (et éventuellement d'autres fichiers préexistants). Vérifier que le conteneur correspond au hostname.
3. Cliquer Download workspace ZIP. Vérifier workspace/livrable/recette-p1.txt et workspace/projects/TP01/src/recette-p1.txt dans l'archive, sans sous-ZIP. Si le workspace ne contient rien, le statut du détail est empty (0 fichier), même si les dossiers existent.
4. Ajouter un nouveau fichier P1 dans livrable, recollecter et télécharger une nouvelle fois. Le numéro de capture s'incrémente et le nouveau fichier figure dans le ZIP.
5. Avec P1 seul coché, Send documents : choisir un nom de test inédit (par exemple consigne-recette.pdf). Vérifier l'arrivée directement dans ~/workspace/exchange/consigne-recette.pdf, sans nouveau dossier delivery-UUID. Le même nom ne peut pas écraser le fichier existant : l'opération indique un conflit ; utiliser un nom différent. Vérifier l'absence de ce fichier dans P2 si P2 n'était pas sélectionné.
6. Refaire une collecte après l'envoi : le nouveau fichier exchange doit être visible dans le ZIP. Les anciens répertoires delivery-* ne sont ni déplacés ni supprimés.
7. Si la collecte échoue alors qu'une opération administrateur est en cours, attendre sa fin et recommencer. Si aucune opération n'est active, vérifier qu'un seul dashboard et un seul portail sont démarrés ; relever Recent operations, le numéro de snapshot et le conteneur. Ne pas détruire la session pour diagnostiquer.

## Validation

Tests de non-régression sur le verrou partagé, les inspections qui n'interrompent plus les collectes, le refus d'une capture obsolète, les répertoires vides et les ZIP construits à partir d'un flux TAR Docker simulé. Le récepteur a été testé en processus Linux non-root (écriture directe, collision et refus d'un lien symbolique). Test navigateur Chromium avec serveur de test : sélection automatique du participant, contenu de la dernière capture, téléchargement ZIP vérifié et chemin de livraison direct.
La recette réelle sur Windows et Docker Desktop reste à effectuer.
