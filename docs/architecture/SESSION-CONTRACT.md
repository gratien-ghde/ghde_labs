# Contrat et cycle de vie des sessions

## 1. Identité

Une affectation crée une session UUID pour un triplet unique (group_id, participant_id, lab_id). La session mémorise lab_version, backend (docker), état et created_at. Elle n'est ni un compte WebGoat ni une tentative pédagogique. Le projet Compose porte le nom `ghde-s-<UUID sans tirets>` ; les labels Compose de ce projet identifient les ressources. Les ports hôte dynamiques ne constituent pas des identifiants stables.

![Cycle de vie effectif](../diagrams/lifecycle.png)

## 2. Opérations

| Opération | Conditions / effet | Données |
|---|---|---|
| Provision | Valide Compose et images, démarre et vérifie services ; NEW ou DESTROYED notamment | Crée environnement ; affectation conservée |
| Start | Environnement provisionné, configuration compatible | Redémarre les ressources existantes |
| Stop | Configuration compatible | Arrête conteneurs, données préservées tant qu'ils existent |
| Reset | Action destructive confirmée ; configuration compatible | Réinitialisation par backend ; ne pas l'utiliser comme sauvegarde |
| Recreate environment / reprovision | Prévalide lab/version, Compose et images avant destruction ; recrée et vérifie santé | Efface données de l'environnement, conserve UUID et historique hôte |
| Destroy | Confirmation, nettoyage ciblé par labels même si Compose a changé | Supprime conteneurs, réseaux et volumes du projet ; affectation conservée |
| Inspect | Lecture persistée et observation Docker | N'altère pas l'état |
| Access | Renvoie des accès effectifs seulement si RUNNING et modèle conforme | Pas de garantie de port permanent |

Le dashboard filtre les actions selon l'état. Les états transitoires persistés sont PROVISIONING (provision, start, stop), RESETTING, DESTROYING. La fin réussie d'un provision/start/reset/reprovision est RUNNING ; stop aboutit à STOPPED. Une exception persiste ERROR et last_error. READY et EXPIRED existent dans l'enum, mais ne représentent pas un mécanisme normal de quota/expiration automatique de cette version.

## 3. Garde-fous et incohérences

La configuration déployée est identifiée par un SHA-256 du Compose validé (pas nécessairement le hash des octets du fichier brut). Un changement de version de lab est distinct d'un changement de config. Inspect conserve l'observation et signale configuration_matches/configuration_error ; l'accès est fermé si incohérent. Start/stop/reset ne doivent pas appliquer silencieusement une nouvelle configuration. Destroy ne dépend plus de l'ancien hash ; reprovision applique la définition courante du même lab versionné après contrôle.

Le verrou global d'opérations locales (`runtime`, voir stockage) peut bloquer une collecte concurrente : attendre la fin d'une opération avant de retenter. Une perte de processus peut laisser un état transitoire ; inspecter puis utiliser une action opérateur adaptée. Pas de réconciliation globale automatique en cas de panne.

## 4. Retrait et suppression logique

Remove lab retire une affectation ; les ressources provisionnées doivent être détruites auparavant. Une affectation retirée peut être restaurée. Supprimer un groupe/participant exige également la destruction des environnements concernés ; quand l'historique existe, il est archivé et protégé contre la réutilisation ambiguë des identités. L'historique pédagogique et le chat ne font pas partie des données Docker supprimées.

## 5. Séquence du reprovisionnement

1. Charger la session et vérifier identité de projet et lab/version.
2. Valider la définition actuelle et vérifier la présence des images.
3. Persister RESETTING avec hash en attente ; retirer les accès.
4. Détruire les seules ressources du projet ; confirmer leur absence.
5. Provisionner ; contrôler services et santé.
6. Persister RUNNING, hash, accès, observation et last_reprovisioned_at.
7. En cas d'échec, persister ERROR ; l'ancien environnement peut avoir été perdu après l'étape 4.

Avant les étapes destructives, copier les travaux vers le stockage hôte par collecte/export. Les fichiers de référence montés depuis le catalogue ne sont pas des données individuelles à effacer.

Sources : `models.py`, `session_manager.py`, `docker_backend.py`, `storage.py`, `application/session_management.py`.
