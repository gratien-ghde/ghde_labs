# Sprint 05.2.3 — Échanges formateur vers participants

Ce ZIP est **cumulatif 05.2.2 + 05.2.3**, basé sur la copie du projet au sprint 05.2.1 (hotfix Windows). Il ne contient ni données runtime, ni environnements virtuels, ni configurations LAN personnelles, ni contenus des labs. Il peut aussi être appliqué si 05.2.2 est déjà installé.

## Installation Windows

Arrêter le dashboard et le portail participant. Sauvegarder la totalité de runtime/ (base et artefacts) et les éventuelles modifications locales des sources. Depuis la racine du projet :

    Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2.3-learning-exchange.zip" -DestinationPath (Get-Location).Path -Force
    $py = '.\.venv\Scripts\python.exe'
    & $py -m unittest discover -s tests/unit -v

Aucune nouvelle dépendance, modification Compose, reconstruction d'image ou reprovision de session n'est nécessaire avec l'image workstation 05.2.1. La migration additive de la base learning v2 vers v3 crée la table d'historique des livraisons à la première utilisation. Le schéma principal des sessions ne change pas. Pour revenir à un ancien code 05.2.2, restaurer une sauvegarde cohérente de runtime/ faite avant la migration, en sachant que les événements postérieurs seraient alors perdus.

Terminal formateur :

    $py = '.\.venv\Scripts\python.exe'
    & $py -m ghde_labs dashboard --deployment .\config\deployment.local.example.yaml

Terminal participant (si nécessaire) :

    $py = '.\.venv\Scripts\python.exe'
    & $py -m ghde_labs participant-portal --deployment .\config\deployment.local.example.yaml

Accéder à http://localhost:8765/learning.

## Recette du sprint 05.2.3

1. Dans Sessions, démarrer au moins deux sessions du même groupe et du même lab.
2. Dans Learning, sélectionner le groupe puis le lab. Cocher uniquement le premier participant.
3. Dans **Send documents**, sélectionner ou déposer un PDF, un fichier texte et/ou une archive ZIP depuis le PC formateur. Vérifier la liste des fichiers puis cliquer **Send selected documents**. Confirmer les noms et les destinataires.
4. Attendre **Operation delivered**. Ouvrir la workstation du participant puis :

       ls -lt ~/workspace/exchange/
       find ~/workspace/exchange -maxdepth 2 -type f

   Les fichiers se trouvent dans un nouveau dossier delivery-UUID. Le second participant, qui n'était pas coché, ne reçoit rien.
5. Cliquer sur le nom du premier participant dans Learning. **Document delivery history** présente statut, date, fichiers, tailles et chemin. Les métadonnées SHA-256 sont conservées dans la base et exposées à l'API privée.
6. Cocher **Select all**, joindre un document commun et envoyer. Vérifier que les deux participants reçoivent le nouveau dossier, sans écrasement du premier envoi.
7. Arrêter une session, puis recommencer sur les deux participants : résultat global partial, session en cours d'exécution delivered, session arrêtée failed. Redémarrer cette dernière et refaire l'envoi uniquement pour elle.
8. Réactualiser le dashboard et vérifier que l'historique reste disponible. Après destruction/reprovision, l'historique reste disponible mais ne garantit pas la présence des fichiers dans le nouveau conteneur. Les fichiers envoyés sont enregistrés dans le workspace et peuvent être collectés avec le collecteur précédent.

Pour tester les fonctions 05.2.2 (collecte, récupération ZIP, publication de corrections), suivre INSTALL-SPRINT-05.2.2.md.

## Choix et limites

- La sélection est explicitement limitée au groupe **et au lab** sélectionnés, avec un maximum de 100 sessions. Le bouton Select all n'inclut pas les autres labs.
- Tous les formats de fichiers ordinaires sont acceptés. Maximum 20 fichiers, 50 MiB par fichier et 100 MiB par envoi. Pour un dossier, le compresser en ZIP ; aucun fichier ZIP n'est décompressé ni exécuté automatiquement.
- Les documents sont déposés dans un sous-dossier unique de /home/student/workspace/exchange. /opt/ressources reste en lecture seule et /opt/correction conserve sa fonction séparée.
- La destination est fixe, la session et son conteneur sont revérifiés sous le verrou du cycle de vie, les chemins couverts par des montages sont refusés. Le récepteur Docker s'exécute comme student non-root et crée uniquement des fichiers ordinaires sans suivre de liens symboliques, avec contrôle d'intégrité.
- Les documents envoyés sont temporaires sur le serveur et supprimés après le traitement ; **seules leurs métadonnées d'audit sont conservées**. Pas de bibliothèque de documents, de téléchargement automatique des originaux ou de file d'attente hors ligne pour les sessions arrêtées. Conserver les originaux sur le PC formateur.
- Un envoi interrompu ou en échec peut avoir écrit une partie des fichiers ; l'état failed indique que la livraison complète n'est pas confirmée. Un redémarrage/reprovision ne rejoue pas un envoi. Une opération interrompue brutalement peut rester pending dans l'historique.
- Le dashboard reste privé/local, sans Moodle. Le service de livraison et l'adaptateur runtime sont séparés pour réemploi par une future API commerciale. Authentification multi-tenant, domaines Internet et stockage durable distant sont hors de ce sprint.

## Validation

228 tests automatisés réussis dans l'environnement de développement, dont les tests d'intégrité et de refus de liens symboliques du récepteur Linux (ce dernier est ignoré sur Windows). Docker Desktop et l'image réelle restent à valider sur le PC formateur.

Parcours Chromium testé avec runtime simulé : sélection individuelle, glisser-déposer, envoi groupé et résultat partiel, historique, collecte, téléchargement et publication du corrigé.
