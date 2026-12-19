# Architecture réseau et accès

## 1. Plan actuel

![Réseau et frontières d'accès](../diagrams/network.png)

| Flux | Destination | Conditions |
|---|---|---|
| Opérateur → dashboard | 127.0.0.1:8765 par défaut | Hôte seulement, pas d'authentification multi-administrateur |
| Participant → portail | localhost:8766 en local ; IP privée liée au DNS en LAN | Invitation individuelle |
| Participant → application | origine par session et endpoint, même listener portail | Ticket éphémère puis cookie dédié |
| Passerelle → service Docker | 127.0.0.1:port dynamique | Validation live + session RUNNING |
| Workstation → autres services | Réseau Docker du projet | DNS Docker, ex. juice-shop |
| Moodle/Internet | Aucun | Mode online refusé |

Les ports conteneurs APPSEC sont 7681 (ttyd), 7682 (éditeur), 3000 (Juice Shop), 8080 (WebGoat) et 9090 (WebWolf). OT ne fournit actuellement que 7681/7682. Tous sont publiés sur loopback hôte. Aucun port hôte fixe n'est réservé pour chaque session ; ne pas partager ces URL directes.

## 2. Invitation et accès

Le formateur crée un lien `http://localhost:8766/participant/s/<session-id>/#<secret>` en local. Le secret aléatoire n'est stocké qu'en empreinte SHA-256. Activation unique, au plus 24 h ; durée d'accès 1 à 720 h (168 h proposées). L'activation échange le secret contre un cookie navigateur scoped à la session ; renouvellement révoque l'ancien navigateur. Une invitation ancienne sans scope n'est pas une invitation actuelle : régénérer.

Le portail résout les endpoints autorisés à chaque lancement, vérifie le propriétaire de session, l'état RUNNING et les observations. La passerelle émet un ticket à usage unique de 60 s puis un cookie de l'origine applicative. Le proxy transmet HTTP et WebSocket et contrôle origine/hôte/autorisation. Les services n'utilisent pas tous un compte applicatif commun : WebGoat conserve son inscription propre. Le chat et la progression ne nécessitent pas le mot de passe WebGoat.

Le proxy local est une frontière logique ; il ne rend pas les ports loopback sûrs contre quelqu'un ayant accès à l'hôte. HTTP sans TLS en local/LAN n'est pas adapté à une infrastructure non maîtrisée.

## 3. Profil local recommandé

```yaml
mode: local
public_base_url: http://localhost:8766
bind_host: 127.0.0.1
port: 8766
app_domain: localhost
```

Utiliser le même profil pour les deux serveurs. Le dash admin reste loopback, quelle que soit la configuration du portail. `localhost` désigne toujours la machine du navigateur. Les origines générées sous *.localhost doivent se résoudre vers loopback ; en cas de problème vérifier navigateur et résolution locale, ne pas contourner en désactivant le contrôle Host.

## 4. LAN privé (option expérimentale)

Le Wi-Fi ou câble Ethernet transporte des paquets ; il ne remplace ni le DNS ni l'isolation des labs. Exemple plan de réseau indépendant : hôte 192.168.50.10/24 ; clients dans le même /24. Utiliser uniquement un réseau d'exercice privé isolé, sans route vers le réseau d'entreprise ou Internet. Ne pas utiliser une adresse publique ni deux interfaces avec sous-réseaux identiques pour le réseau d'exercice.

```powershell
$py = '.\.venv\Scripts\python.exe'
$env:PYTHONUTF8 = '1'
& $py -m ghde_labs deployment lan-plan --ip 192.168.50.10 --cidr 192.168.50.0/24 --output .\config\deployment.lan.yaml
& $py -m ghde_labs deployment check --deployment .\config\deployment.lan.yaml
```

Ce sont des exemples d'adresses, à adapter à la carte réellement active. Le plan est un brouillon ; ne pas démarrer en contournant la vérification. Il faut configurer le DNS du réseau de formation pour portal.ghde.test et *.apps.ghde-labs.test vers l'IP de l'hôte (suffixes .test ou .internal distincts). Le serveur DNS et le DHCP ne sont pas fournis par GHDE-Labs. Vérifier la résolution également depuis les postes participants. Le partage Windows ICS peut déjà occuper le port DNS 53 ; changer d'architecture LAN si nécessaire.

Configurer le pare-feu hôte pour le seul listener participant, limité au réseau de formation. Vérifier absence d'accès direct aux ports Docker, à l'administration et aux réseaux non autorisés, y compris les sorties des conteneurs. Le contrôle deployment check vérifie l'IP, les DNS, les bindings Docker et l'attestation, mais ne prouve pas l'absence de fuite réseau.

Seulement après vérifications effectives, renseigner lan_isolation_verified à true puis répéter le diagnostic. Démarrer les deux scripts avec `-Deployment .\config\deployment.lan.yaml`. Option `deployment check --live --deployment ...` pour vérifier la passerelle démarrée. Générer de nouvelles invitations utilisant cette origine. En cas d'échec, rester en mode local.

## 5. Évolution commerciale

Le mode online réservé refuse l'activation même avec HTTPS. Avant commercialisation : authentification/RBAC formateur, runtime isolé des utilisateurs non fiables, politique de sortie réseau, reverse proxy TLS, renouvellement/révocation, quotas, monitoring, sauvegardes testées, licence et RGPD. Un simple passage de bind_host vers 0.0.0.0 n'est pas une solution. Voir [critères sécurité](../security/SECURITY.md).
