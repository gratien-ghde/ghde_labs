# Sprint 05.2.5 — Correction de l'isolation du portail participant

## Diagnostic

Le portail utilisait un cookie commun à tous les participants sur un même navigateur.
L'ouverture d'une seconde invitation pouvait remplacer le cookie de la première,
tandis que son onglet conservait le nom initial. Un clic sur Ouvrir pouvait alors
lancer l'application de la seconde session (les identifiants d'endpoint sont
identiques d'une session à l'autre pour le même service).

Le portail utilise désormais des URL `/participant/s/<session-id>/` et des
cookies propres à chaque chemin de session. Les API de lecture et de lancement
vérifient côté serveur que le cookie authentifie précisément la session de l'URL.
Une ancienne page sans identifiant de session ne peut plus lancer d'application.
Le portail affiche également le groupe et l'identifiant du participant.
Les anciennes invitations encore inutilisées sont compatibles et redirigent vers
l'URL individuelle ; les accès déjà activés doivent être renouvelés.

## Installation Windows

Le ZIP est un patch cumulatif depuis 05.2.1 (hotfix Windows), incluant 05.2.2,
05.2.3 et 05.2.4. Arrêter les processus dashboard et participant-portal (Ctrl+C),
fermer les anciens onglets du portail et des applications, sauvegarder runtime/
et les modifications locales de code, puis, depuis la racine du projet :

    Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-sprint05.2.5-participant-isolation.zip" -DestinationPath (Get-Location).Path -Force
    $py = '.\.venv\Scripts\python.exe'
    & $py -m unittest discover -s tests/unit -v

Aucun rebuild, destroy, reset, reprovisionnement, changement de Compose ou
migration de base nécessaire sur 05.2.4. Les données existantes sont conservées.
Dans deux terminaux PowerShell distincts, depuis la racine du projet :

    & .\.venv\Scripts\python.exe -m ghde_labs dashboard --deployment .\config\deployment.local.example.yaml

    & .\.venv\Scripts\python.exe -m ghde_labs participant-portal --deployment .\config\deployment.local.example.yaml

Utiliser le même profil réel dans les deux commandes si le profil local diffère.
Pour LAN, les exigences d'isolation et de DNS restent inchangées.

## Recette : deux participants dans le même navigateur

1. Vérifier les conteneurs existants : `docker ps --filter "label=com.docker.compose.service=workstation"`.
   Identifier chaque conteneur par le label/projet de sa session, et non par le
   nom générique affiché dans le terminal.
2. Dans Participant Access du dashboard (http://127.0.0.1:8765/participant-access),
   renouveler les invitations P1 et P2 : cela révoque leurs anciens accès et
   leurs tickets. Ne pas réutiliser d'anciens liens déjà consommés.
3. Ouvrir les deux nouvelles invitations, dans deux onglets du même profil de
   navigateur. Vérifier les deux identités et les URL propres à chaque session.
4. Après l'ouverture de P2, revenir sur P1, cliquer sur Ouvrir pour son terminal,
   puis exécuter :

       hostname
       find ~/workspace -maxdepth 4 -type f

   Le hostname doit correspondre au conteneur de P1. Répéter pour P2.
   Actualiser chaque portail et refaire le test dans l'ordre inverse.
5. Avec les sessions du diagnostic du 17/12/2026, P1 était 721e123a7dac (session
   d4943a68-b1be-4dec-adaa-f303203a4e94) et P2 937ec17094d5 (session
   2a5ef999-3977-4227-9355-3e852783100c). Les ID changent si les conteneurs sont
   recréés. Les documents déjà envoyés à P1 étaient dans son dossier exchange,
   les fichiers rapport.txt, test-p1.txt, source.c et projects/TP01/src/main.txt
   étaient dans le workspace de P2. Ne pas recopier automatiquement entre les
   participants : ces données n'ont pas été déplacées par le correctif.
6. Dans Learning, sélectionner uniquement P1, envoyer un fichier témoin,
   puis vérifier qu'il apparaît dans son exchange, pas dans P2. Créer un
   fichier témoin différent dans chaque workspace, faire Collect workspace puis
   Download workspace ZIP sur chaque participant et vérifier les contenus.
7. Vérifier que la déconnexion de l'un ne déconnecte pas l'autre.

## Validation et limites

237 tests unitaires réussis ; test navigateur Chromium réel sur deux sessions
simulées, avec serveur HTTP de test et base SQLite réelle, y compris activation
des deux invitations, actualisation, tickets de passerelle et ouverture de deux
origines distinctes. Les environnements Windows/Docker réels restent à valider
sur le PC du formateur. Ce correctif traite le défaut de sélection de session
du portail, pas l'intégralité des exigences de sécurité d'un service commercial.
Ne pas ouvrir le lab à de vrais participants avant la recette.
