# Sécurité — état réel et critères bloquants

Référence code : Sprint 05.3.5.2. Ce document est une analyse statique des mécanismes présents, pas une certification de sécurité.

## Contrôles actuellement implémentés

| Domaine | Contrôles présents | Limites |
|---|---|---|
| Dashboard | Listener 127.0.0.1, TrustedHost, headers CSP/no-store, écritures contrôlées | Pas d'authentification multi-admin/RBAC ; accès à l'hôte = confiance |
| Invitations | Entropie aléatoire, SHA-256 en DB, usage unique et expiration, cookie par session, révocation | HTTP local/LAN, secret à protéger, pas d'identité LMS |
| Gateway | Origines par endpoint, ticket/cookie dédiés, ciblage interface loopback, contrôle propriétaire et état runtime, HTTP/WS | Pas un périmètre d'isolation VM complet ; ne pas exposer Docker |
| Conteneurs | Projet par session, publication loopback, limites Compose, cap_drop/no-new-privileges sur labs fournis | Isolation Docker partagée, sorties réseau et IPv6 non prouvées, images vulnérables par conception |
| Collecte | Chemins et endpoints déclarés, extraction bornée, vérification intégrité, verrou partagé | Données provenant d'un environnement participant non fiables ; pas de certification de résultats |
| Progression en direct | Invitation liée à la session, vérification avant/après, POST même origine, cible Juice Shop fixe et configuration serveur ; temporisation, verrou local, normalisation et aucune écriture de preuve | Lecture d'un runtime non fiable, protection de débit locale seulement ; pas une note |
| Documents | Ciblage explicite, limites, pas d'écrasement de l'exchange, correction privée jusqu'à publication | Publication non révocable au sens pédagogique |
| Éditeur | Racine workspace, noms/chemins contrôlés, refus symlinks, limites, révisions et conflits | Service local, pas un IDE ou stockage SaaS audité |
| Chat | Scope session/groupe, adhésion/canal, texte échappé, limite 2000 caractères, débit borné | Texte en clair sur disque, pas de modération/rétention avancée |
| LAN | CIDR privé, DNS distinct, diagnostic bindings et attestation | Diagnostic connectivité uniquement ; attestation ne prouve pas l'isolement |

Le code refuse online. Ne jamais publier le dashboard, les ports Docker ou le service Docker sur Internet. Le réseau privé seul n'est pas une garantie. Les ressources et journaux peuvent contenir des secrets de formation. Ne pas utiliser de données réelles non nécessaires.

## Critères historiques à valider avant commercialisation


## Frontières de confiance

Participant et VM de lab non fiables. Les règles nftables du TP sont volontairement modifiables ; elles ne protègent pas l'infrastructure commerciale. Le réseau de management, le reverse proxy et le service d'orchestration sont des composants de confiance distincts. Aucune exposition directe de ttyd, des applications vulnérables, du socket Docker ou de l'API Proxmox.

## Contrôles à réaliser et prouver

- [ ] Authentification et contrôle propriétaire/session sur toutes les routes et WebSocket ; interdiction des accès directs ; révocation active au stop/expire.
- [ ] Protection CSRF, validation des paramètres, aucune commande shell arbitraire construite depuis des entrées utilisateur ; tests d'accès horizontal et vertical.
- [ ] VM indépendante par session publique ; réseaux d'accès isolés ; interdiction des accès latéraux et à l'administration ; tests IPv4 et IPv6.
- [ ] Sorties Internet bloquées par défaut hors VM ; pas de transfert vers LAN/hôte ; exceptions de maintenance temporaires et contrôlées.
- [ ] Conteneurs non privilégiés par défaut ; capacités minimales ciblées pour le firewall et les captures ; aucun montage hôte sensible ni Docker socket dans les labs.
- [ ] Images épinglées et inventaire composants ; scan de dépendances, correctifs de l'infrastructure, procédure de mise à jour des templates.
- [ ] Quotas VM et conteneurs (CPU, mémoire, stockage, processus), limites de concurrence et protection contre la saturation du stockage thin.
- [ ] Secrets hors Git et logs ; jeton Proxmox à privilèges limités ; authentification et rôles du dashboard.
- [ ] Tests de reset, destruction, panne et reprise ; sauvegardes restaurées en environnement de test.
- [ ] LTI : signatures, issuer, audience, nonce/state, contrôle du déploiement et des droits ; aucun droit basé uniquement sur une URL ou un identifiant fourni par le navigateur.
- [ ] RGPD : minimisation, rétention, accès opérateurs, information et sous-traitants ; licences et droits commerciaux des images/logiciels/contenus vérifiés.
- [ ] Supervision, procédure d'incident, mécanisme de désactivation et support. Recette formalisée signée par le responsable de mise en service.

Les preuves et rapports de tests sont conservés hors Git s'ils contiennent des données sensibles. Le prototype Docker local n'est pas autorisé pour des utilisateurs publics.

## Évaluation pratique (05.3.5.2)

Le calcul et la validation ont lieu côté serveur formateur. Le portail participant ne lit que la dernière projection publiée de sa session après autorisation, sans IDs de preuve ni brouillon. Les règles et résultats sont historisés ; l’intégrité du blob est vérifiée avant validation/publication. Les données proviennent néanmoins d’un runtime volontairement vulnérable : un hash atteste la fidélité d’une copie, pas l’absence de fraude ni la maîtrise réelle. Le mécanisme ne constitue pas un dispositif d’examen certifiant. Les exigences de cloisonnement existantes restent applicables.
