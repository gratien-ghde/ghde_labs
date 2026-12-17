# Sprint 05.2.4 — Export direct du workspace et confirmation des livraisons

Patch cumulatif basé sur le projet 05.2.1 (hotfix Windows), incluant 05.2.2, 05.2.3 et 05.2.4. Peut être installé sur le projet 05.2.3 déjà utilisé. Ne contient aucune configuration LAN, donnée runtime, image Docker ou contenu de lab.

## Installation

Arrêter le dashboard et le portail participant. Depuis la racine du projet, sauvegarder runtime/ et les éventuelles modifications locales des sources :

    Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2.4-workspace-export.zip" -DestinationPath (Get-Location).Path -Force
    $py = '.\.venv\Scripts\python.exe'
    & $py -m unittest discover -s tests/unit -v

Aucun rebuild, reprovisionnement, nouveau paquet ou changement de schéma par rapport au sprint 05.2.3. Les conteneurs doivent déjà disposer du workspace standard 05.2.1 et de /opt/ressources.

Relancer le dashboard privé :

    & $py -m ghde_labs dashboard --deployment .\config\deployment.local.example.yaml

Relancer également le portail participant avec ce même profil si nécessaire.

## Recette — workspace

1. Dans Learning (http://localhost:8765/learning), sélectionner le groupe et le lab, puis un ou plusieurs participants ayant une session provisionnée.
2. Sur un participant, créer un fichier de test dans ~/workspace/livrable et placer une ressource de test dans le répertoire hôte labs/GHDE-APPSEC-001/ressources (ou celui du lab en cours). Vérifier que la ressource est visible dans /opt/ressources.
3. Cliquer **Collect workspace** et attendre collected. Cette action est indépendante de la liste des exercices ; elle capture les deux chemins standards dans un même nouvel instantané non noté.
4. Cliquer **Download workspace ZIP**. Pour un participant, les dossiers sont à la racine :

    workspace/
        exercises/
        projects/
        exchange/
        livrable/
    ressources/
        ...
    manifest.json

   Pour plusieurs participants, chaque paire de dossiers est sous participant-ID/. Aucun ZIP imbriqué ni dossier exercise-ID/attempt-ID dans cet export. Le manifeste identifie les instantanés et les artefacts vérifiés. Les solutions de référence /opt/correction restent séparées, non incluses automatiquement.
5. Pour changer le contenu, refaire Collect workspace, puis télécharger : seul le dernier instantané complet par participant est exporté. Si la dernière collecte est partielle ou a échoué, relancer la collecte ; le système refuse de mélanger des ressources historiques avec un espace de travail plus récent. Les deux captures sont effectuées successivement sous le verrou du cycle de vie, mais ne constituent pas une image atomique du système de fichiers si le participant modifie des fichiers en parallèle.
6. Cliquer sur le nom d'un participant puis **Download latest workspace ZIP** pour obtenir son export individuel. L'historique, les exports par artefact, **Collect exercise** et **Download all artifacts** restent disponibles comme auparavant. Les anciens instantanés n'ont pas automatiquement de ressources ; effectuer la nouvelle collecte dédiée.

L'export direct fonctionne à partir de snapshots stockés et reste disponible après destruction. Il est limité à 512 MiB décompressés et 100 000 entrées par téléchargement. Les limites des collecteurs existants restent en vigueur. Ne pas exécuter automatiquement les fichiers remis par un participant.

## Recette — envoi de documents

Le chemin de livraison est ~/workspace/exchange/delivery-UUID/. Les originaux ne sont pas écrasés et le dossier exchange est recréé s'il a été supprimé, à condition que les répertoires parents soient présents et ne soient pas des liens symboliques.

1. Cocher uniquement le participant P1 (RUNNING), puis **Send documents** et joindre un fichier de test.
2. Attendre la fin de l'opération. Le moteur exige désormais un reçu structuré du récepteur du conteneur après vérification des octets et de leurs empreintes SHA-256. Le transport des arguments du récepteur est encodé en ASCII afin de réduire le risque lié aux citations et caractères spéciaux sous Windows. Les octets de fichier restent envoyés dans un flux TAR binaire.
3. Dans Recent operations, ouvrir la dernière opération Send documents. Si le statut est delivered, le chemin exact et les noms de fichier sont affichés. Dans le terminal du destinataire :

       whoami
       find ~/workspace/exchange -maxdepth 2 -type f

4. Vérifier que le fichier est absent du second participant non sélectionné. S'il n'est pas visible, recopier le statut, le message d'erreur et le chemin affiché dans Recent operations, ainsi que l'affichage du terminal ci-dessus. Ne pas recréer la session avant le diagnostic.
5. Relancer avec plusieurs participants. Un statut failed n'affirme pas qu'aucun octet n'a été écrit : le récepteur peut avoir échoué après une écriture partielle. L'historique reste disponible après destruction mais la livraison ne sera pas rejouée automatiquement.

Le symptôme du PC Windows n'a pas encore été reproduit dans un Docker Desktop réel. La confirmation du récepteur et les diagnostics doivent être validés sur ce PC. Aucune exposition réseau ni dépendance Moodle introduite.

## Validation

234 tests automatisés réussis dans l'environnement de développement, incluant la collecte indépendante du YAML, les archives directes, le choix du dernier snapshot, l'absence de mélange en cas d'échec, l'intégrité, le transport des documents et le test Linux du récepteur. Ce dernier est ignoré sous Windows.

Recette Chromium avec runtime simulé réussie : collecte standard, ZIP direct individuel/groupé incluant les ressources et affichage du chemin de livraison.
