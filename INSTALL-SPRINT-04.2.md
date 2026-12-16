# Sprint 04.2 — Déploiement sur réseau privé (LAN)

## Périmètre

Même portail, gateway HTTP/WebSocket, session, invitation et catalogue qu'en local. Le Dashboard reste sur 127.0.0.1:8765 ; seul le port du portail écoute sur l'IPv4 de formation. Les ports Docker restent sur loopback. Aucun changement de lab, de schéma SQLite ou d'environnement Python. `online` reste volontairement indisponible. Ce sprint fournit le mode opératoire de déploiement et ses diagnostics ; il ne certifie pas l'isolation du réseau.

## 1. Installation

Arrêter les deux serveurs. Sauvegarder `runtime` et les modifications locales. Extraire le ZIP à la racine du dépôt (sans dossier parent). Le ZIP ne contient ni `.venv`, ni `runtime`, ni `config/deployment.yaml`, ni un profil LAN privé. Aucun nouveau paquet n'est ajouté par rapport au Sprint 04.1.

```powershell
cd C:\dev\ghde_labs
$py = '.\.venv\Scripts\python.exe'
& $py -m unittest discover -s tests/unit -v
```

## 2. Réseau de test dédié

Utiliser un réseau de formation autorisé, physiquement ou logiquement séparé du SI client et des autres réseaux. Pas de redirection de ports WAN, ni de tunnel public, ni de pont vers le réseau d'entreprise. Le PC serveur doit disposer d'une IP stable (réservation DHCP sur le routeur de formation). Ne pas modifier le réseau d'un client sans autorisation. Un Wi-Fi privé n'est pas à lui seul une frontière d'isolation. HTTP est non chiffré : pilote sur réseau de confiance uniquement, pas de données sensibles ni de stagiaires non fiables avant validation.

Sur le serveur, relever l'adresse de l'interface de formation et sa longueur de préfixe, et non l'adresse WSL/Docker/VPN :

```powershell
Get-NetIPAddress -AddressFamily IPv4 | Select-Object InterfaceAlias,IPAddress,PrefixLength
Get-NetConnectionProfile
```

Exemple : IP 192.168.50.10, réseau 192.168.50.0/24. Remplacer les deux valeurs par le réseau réel :

```powershell
& $py -m ghde_labs deployment lan-plan --ip 192.168.50.10 --cidr 192.168.50.0/24
```

Cette commande écrit `config/deployment.lan.yaml`, avec `lan_isolation_verified: false`. Elle refuse d'écraser un fichier existant. Modifier le brouillon si l'IP change. Le profil LOCAL existant n'est pas écrasé. Les deux serveurs doivent toujours utiliser le même profil.

## 3. DNS de formation

Configurer sur le DNS du réseau de formation (ex. routeur compatible dnsmasq) :

```text
address=/portal.ghde.test/192.168.50.10
address=/apps.ghde-labs.test/192.168.50.10
```

Les valeurs sont également retournées par `lan-plan`. Sur un autre resolver, utiliser un enregistrement A pour le portail et un wildcard A `*.apps.ghde-labs.test` vers la même IP. DHCP doit distribuer ce DNS au serveur ET aux participants. Cette configuration est faite une fois sur le réseau, pas sur chaque machine ; pas de client GHDE à installer. Un fichier hosts ne prend pas en charge les wildcards. Si le routeur ne permet pas cette configuration, un résolveur dédié compatible est nécessaire (non fourni). Vérifier que les navigateurs n'envoient pas ces noms privés à un proxy ou à un résolveur DNS-over-HTTPS externe ; utiliser la configuration autorisée de l'environnement.

```powershell
& $py -m ghde_labs deployment check
```

La commande est en lecture seule : vérifie que l'adresse est assignée au serveur, la résolution DNS du portail et d'un nom aléatoire sous le wildcard, et les ports publiés des conteneurs GHDE présents dans le moteur Docker courant. Les warnings ne signifient pas que le LAN est prêt. `probe_app_origin` donne un nom de test sans secret. La commande ne modifie pas les DNS, firewall, Docker ni SQLite. `--live` ajoute des probes HTTP une fois le serveur lancé.

## 4. Containment avant activation

Avant d'activer le portail, vérifier avec le responsable réseau et sur des équipements de test autorisés :

- Aucun accès depuis les conteneurs vers les SI/Internet, services de gestion Docker, ports de gestion de l'hôte ou autres sessions, sauf flux pédagogiques explicitement autorisés ; tester des destinations contrôlées connues, pas un scan du réseau client. Vérifier également l'absence de routes ou montages partagés qui contournent l'isolation. Docker Desktop bridge standard ne garantit pas l'absence de sorties réseau.
- Aucun accès direct depuis un poste participant aux ports Docker, au dashboard, aux services d'administration de l'hôte ou au réseau d'une autre session. Les conteneurs vulnérables restent sur loopback ; vérifier aussi que la version/configuration de Docker respecte ce binding.
- Utiliser des données fictives, aucune connexion à un réseau sensible. Valider les règles de pare-feu de l'hôte et l'absence d'exposition via VPN/routeur. Pour un LAN de formation approuvé, autoriser uniquement TCP 8766 sur l'IP/interface de formation, pour le CIDR de formation, avec un profil Windows approprié. Ne jamais désactiver le pare-feu ; ne pas ouvrir 8765, les ports Docker dynamiques ou le port 2375/2376. Le réglage de pare-feu dépend de la politique du site ; il n'est pas automatisé.

Si ces vérifications ne passent pas, rester en LOCAL ; traiter l'isolation avant d'inviter des participants. Une fois les contrôles effectivement vérifiés, éditer `config/deployment.lan.yaml` et mettre `lan_isolation_verified: true`. Cette valeur est une attestation manuelle, pas une preuve automatique. La restriction CIDR ajoutée à l'ingress HTTP/WS ne remplace ni les droits individuels, ni le confinement des conteneurs.

## 5. Démarrage (deux terminaux)

```powershell
& .\.venv\Scripts\python.exe -m ghde_labs dashboard --deployment .\config\deployment.lan.yaml
```

```powershell
& .\.venv\Scripts\python.exe -m ghde_labs participant-portal --deployment .\config\deployment.lan.yaml
```

Sur le serveur, vérifier :

```powershell
& $py -m ghde_labs deployment check --live
```

Le portail doit répondre 200, le nom d'application de test sans droit 401. Le Dashboard indique `LAN` et l'origine du portail sur Participant access. Le contrôle utilise une connexion directe sans proxy.

## 6. Recette sur le deuxième ordinateur (aucune installation)

Sur un autre PC connecté au Wi-Fi de formation, ouvrir `http://portal.ghde.test:8766/participant/` et vérifier la page d'invitation. Sous Windows, utiliser éventuellement ces commandes de diagnostic intégrées (adapter IP et port, et utiliser le nom renvoyé dans `probe_app_origin` sans `http://` ni port) :

```powershell
Resolve-DnsName portal.ghde.test
Test-NetConnection portal.ghde.test -Port 8766
Test-NetConnection 192.168.50.10 -Port 8765
```

Attendu : portail accessible, port 8765 inaccessible. Tester aussi les ports Docker directs connus de tes propres sessions : ils doivent être inaccessibles via l'IP du serveur. L'échec TCP n'est pas une preuve de l'isolation des conteneurs.

1. Dans le Dashboard, provisionner p1 et p2. Renouveler les invitations, une par session ; ne pas diffuser les tokens dans les logs. Ouvrir chacune sur un appareil/profil navigateur distinct.
2. Vérifier le terminal (saisie de `hostname`, `whoami`), Juice Shop, WebGoat et WebWolf, notamment l'usage des exercices et les échanges WebGoat/WebWolf. Les URL doivent rester sous le DNS de formation, jamais sous 127.0.0.1 ni un port Docker dynamique.
3. Copier l'URL de l'application de p1 (sans ticket) dans le navigateur de p2 : accès refusé. Reprovisionner p1 et relancer son application depuis son portail : même nom logique, nouvelle instance. p2 ne doit pas être interrompu.
4. Révoquer p1 : vérifier le refus de ses prochaines requêtes HTTP et la fermeture du terminal après le délai de contrôle périodique. Vérifier p2 toujours actif.
5. Tester une connexion depuis un réseau hors CIDR autorisé, si possible dans un environnement de test contrôlé : refus. Ne pas exposer le pilote au WAN pour faire ce test.

Le Sprint 04.2 est validé sur site seulement après ces vérifications. Si un test échoue, fournir les statuts de `deployment check --live` et le message d'erreur, sans cookies ni invitations.

## 7. Retour local et commercialisation

Arrêter les deux services et les relancer sans `--deployment` si `config/deployment.yaml` contient le profil LOCAL, ou utiliser `--deployment config/deployment.local.example.yaml` pour les deux. Renouveler les invitations selon le profil choisi. Aucun reprovisionnement, changement de modèle de données ou réécriture de lab n'est imposé par ce changement. Les URL logiques conservent leur identité de session et d'application, mais l'origine DNS change selon le profil. Pour le futur mode commercial, conserver les contrats ; ajouter HTTPS, DNS public maîtrisé, sécurité des cookies, isolation réseau/runtime, contrôle des locataires et tests de charge. Il ne suffit pas de remplacer l'IP par un domaine public. Prochaine brique : moteur pédagogique et résultats persistants indépendants de la durée de vie des conteneurs.
