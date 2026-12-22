# Diagnostic et recette utilisateur

## 1. Problèmes courants

| Symptôme | Vérification | Action |
|---|---|---|
| python.exe non reconnu | Test-Path .venv/Scripts/python.exe ; py -0p | Recréer venv avec Python présent sur ce PC |
| Pip derrière proxy | Trace réseau et configuration entreprise | Utiliser proxy autorisé ; pas de désactivation TLS |
| Docker pull OAuth / wsarecv | docker version, réseau Docker Desktop | Configurer proxy Docker, préparer sur réseau autorisé ou base offline disponible |
| Invalid host header | Hôte exact dans URL, profil des deux serveurs | Local : localhost/127.0.0.1 ; en LAN DNS dédié. Ne pas ouvrir TrustedHost |
| Portail indisponible | Serveur participant lancé et port 8766 | Relancer le script séparé, vérifier le bon profil |
| Le lien commence par localhost sur autre PC | URL générée par dashboard | Configurer LAN, renouveler invitation, pas de remplacement manuel du secret |
| LAN requires ... | Bind IPv4 privée, CIDR, DNS, confirmation | Reprendre plan et check ; ne pas forcer l'attestation |
| DNS FAIL | Résolution portal et wildcard depuis hôte et client | Configurer DNS dédié, vérifier ICS ou routeur |
| Environnement unavailable NEW/STOPPED | Sessions, état et Docker inspect | Provision ou Start selon état ; Actualiser portail |
| Compose configuration changed | Inspect configuration_matches et hash déployé | Collecter/exporter si possible, puis Recreate environment ; destroy ciblé possible |
| Session STOPPED mais aucune ressource | Session copiée d'un autre hôte ou supprimée hors manager | Inspect, vérifier sauvegarde, recreate/provision selon état |
| Another local lifecycle command is active | Recent operations et autres consoles | Attendre puis renouveler ; ne pas retirer le verrou à chaud |
| Workspace inexistant | Image utilisée, hostname et contexte participant | Rebuild image correcte si nécessaire puis recreate après sauvegarde |
| Documents delivered mais absents | Vérifier p1/p2, UUID et hostname | Contrôler dans bon conteneur, ~/workspace/exchange, historique |
| ZIP vide ou ancien | Dernière capture, files count, cible cochée | Créer fichier, collecter, attendre collected, exporter le ZIP workspace (pas exercices) |
| Définition de progression changée | Config et learning.yaml | Recollecter sur session RUNNING |
| WebGoat collecte inexistante | Version 05.3.4.2+ | Normal : collecte retirée. Utiliser WebGoat/WebWolf en pratique uniquement |
| Chat absent | Paramètres groupe, invitation valide, accès navigateur | Activer canal, renouveler si nécessaire, vérifier serveur participant |
| Tests avec points et ERROR | Résumé unittest final, option -v | Les tests de rejet affichent parfois ERROR attendu ; seul résultat final tranche |
| UnicodeDecodeError Windows | Encodage subprocess console | Essayer $env:PYTHONUTF8='1' avant lancement ; rapporter si persiste |

## 2. Identifier le conteneur exact

Ne pas se fier à l'ordre de docker ps. Relier l'UUID de la session au label projet. Exemple PowerShell :

```powershell
$sid = Read-Host 'UUID de la session cible'
$project = 'ghde-s-' + $sid.Replace('-', '')
$container = docker ps -q --filter "label=com.docker.compose.project=$project" --filter "label=com.docker.compose.service=workstation" | Select-Object -First 1
if (-not $container) { throw 'Workstation RUNNING introuvable' }
docker exec --user student $container sh -c 'hostname; whoami; find /home/student/workspace -maxdepth 4 -type f; ls -la /opt/ressources /opt/correction'
```

Dans le terminal Web du participant, lancer hostname et comparer. Le hostname n'est pas un identifiant métier mais permet de vérifier que la fenêtre pointe vers le même conteneur. Ne pas exposer les URL directes des services ou les journaux contenant des secrets.

## 3. Recette fonctionnelle avant formation

| Test | Étapes et résultat attendu |
|---|---|
| T01 Installation | Catalogue, status, Docker et tests unitaires ; deux serveurs en écoute |
| T02 Image | Prepare ; images disponibles ; aucune reconstruction à chaque session |
| T03 Affectation | Créer groupe p1/p2, cocher APPSEC, vérifier NEW |
| T04 Provision | Projets distincts, RUNNING, services sains, ports loopback différents |
| T05 Accès | Transmettre deux liens uniques ; vérifier identité, session et applis correctes |
| T06 Isolation | Créer des fichiers distincts p1/p2 ; observer uniquement son propre workspace, invitation déjà utilisée refusée |
| T07 Editeur | Créer/éditer/déplacer un fichier, upload dossier, download ZIP ; contrôler contenu |
| T08 Partage | Envoyer fichier à p1 seulement puis au groupe ; contrôler exchange, absence d'écrasement |
| T09 Corrigé | Vérifier absence initiale, publier à p1, vérifier /opt/correction et historique |
| T10 Collecte | Créer fichiers nested ; Collect workspace ; ZIP et manifest, bon participant |
| T11 Progression | Charger catalogue, affecter objectifs Juice Shop, résoudre un challenge de test, collecter, vérifier chiffres et JSON |
| T12 Personnalisation | Modifier sélection instructor-led à chaud ; historique et nouvelle collecte |
| T13 Portail | Résoudre un challenge, actualiser la progression sans Collect Juice Shop ; vérifier date, bon scope, absence de nouvelle tentative ; aucun résultat autre participant |
| T14 Chat | Privé p1 ↔ formateur, groupe p1/p2, compteur rouge et lu, désactivation canal |
| T15 Stop/Start | Accès fermé pendant stop ; données conservées après start |
| T16 Recreate | Sauvegarder, modifier environnement de test, recreate ; UUID même, workspace réinitialisé, artefacts conservés |
| T17 Destroy | Nettoyage ciblé p1 ; p2 intact ; retrait/restauration après destruction |
| T18 LAN | Seulement si réseau isolé vérifié : DNS, URL, accès depuis poste 2, refus autres réseaux, tests containment |

T01 à T17 sont une recette manuelle à réaliser sur votre hôte. T18 ne saurait constituer à lui seul une qualification de sécurité. Noter pour chaque cas date, environnement, attendu, observé, OK/KO, éléments de preuve non sensibles.

## 4. Tests de développement

```powershell
& $py -m unittest discover -s tests/unit -v
node tests/js/test_messaging.cjs
```

Le dépôt contient 30 fichiers de tests unitaires Python à la référence, un test Node de messagerie, et tests/browser/sprint0528_file_manager.py (recette navigateur optionnelle, dépendances/conditions propres au script). Les répertoires integration, security et performance ne constituent pas une recette exhaustive. Rapporter les tests skip et les défauts de Docker réel distinctement. Aucun passage de test seul n'autorise une exposition publique.

## Évaluation Juice Shop

- Aucun résultat : vérifier qu'un lab APPSEC est affecté, démarré, que ses objectifs existent dans le catalogue et que le barème est bien défini. Dans Learning, Evaluate crée un résultat à partir d'une collecte officielle.
- Incomplete / unavailable : consulter le détail et corriger le périmètre des challenges ou la collecte. Ne pas assimiler l'échec de collecte à une note nulle.
- Validation ou publication indisponible : relancer Evaluate après changement de règle, d'affectation ou de preuve. Le dernier brouillon complet doit être validé avant publication.
- Le participant voit encore l'ancienne note : vérifier que la nouvelle version est publiée, puis Actualiser dans Mon évaluation. Actualiser la progression seule ne modifie pas une note publiée.
