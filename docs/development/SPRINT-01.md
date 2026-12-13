# Sprint 01 — Terminal Web local

Objectif : migrer le Dockerfile original V2.4 sans modification et valider un premier terminal dans le nouveau dépôt. Le scénario IT/DMZ/OT n'est pas encore implémenté. Le manifeste lab.yaml reste un brouillon décrivant la cible.

## Exécution

Depuis la racine GHDE-Labs, dans PowerShell ou un shell avec accès au moteur Docker local :

```sh
docker version
docker compose version
docker context ls
docker info --format '{{.OSType}}'
docker compose -p ghde-ot001-dev -f labs/GHDE-OT-001/compose.yaml config
docker compose -p ghde-ot001-dev -f labs/GHDE-OT-001/compose.yaml up -d --build
docker compose -p ghde-ot001-dev -f labs/GHDE-OT-001/compose.yaml ps
```

Le moteur doit être local, démarré et de type linux. Ouvrir http://127.0.0.1:7681 dans le navigateur sur le PC hôte. Si le port est occupé, définir GHDE_TERMINAL_PORT (PowerShell : `$env:GHDE_TERMINAL_PORT = '7682'`) avant de relancer Compose et adapter l'URL.

Dans le terminal Web :

```sh
whoami
id
pwd
nmap --version
python3 --version
```

Attendu : utilisateur student non root, répertoire /home/student, versions disponibles et saisie interactive. Le test de santé vérifie HTTP, pas l'interactivité WebSocket.

## Mesure et arrêt

```sh
docker stats --no-stream
docker image ls ghde-terminal
docker compose -p ghde-ot001-dev -f labs/GHDE-OT-001/compose.yaml logs workstation
docker compose -p ghde-ot001-dev -f labs/GHDE-OT-001/compose.yaml down
```

Noter les mesures réellement observées. `down` supprime le conteneur et ses modifications non persistées. L'image reste disponible.

## Limites de sécurité

Prototype local réservé au développeur, sans authentification ni HTTPS. Publication limitée à la boucle locale ; vérifier que le moteur et le port sont bien locaux. Ne pas exposer sur le réseau, ni transférer le port. Le réseau Compose par défaut peut permettre des connexions sortantes : aucune isolation commerciale n'est revendiquée. Aucun montage du socket Docker, aucun mode privilégié. Les capacités Linux sont retirées : certains tests réseau bruts nécessiteront une configuration dédiée au sprint suivant. Limites initiales de 256 MiB, 0,5 CPU et 128 processus à valider. L'image Ubuntu et les paquets ne sont pas figés par digest/version : à traiter avant une release reproductible.

## Critères d'acceptation

- [ ] Docker et Compose opérationnels (moteur Linux local)
- [ ] Configuration Compose valide
- [ ] Construction réussie et conteneur healthy
- [ ] Terminal accessible et interactif, utilisateur student
- [ ] Port publié uniquement sur 127.0.0.1
- [ ] Mesures CPU/RAM/disque consignées
- [ ] Arrêt réussi

Le ZIP de migration V2.4 n'est pas modifié. Validation statique du YAML seulement lors de la préparation de ce patch ; aucun build Docker exécuté ici.
