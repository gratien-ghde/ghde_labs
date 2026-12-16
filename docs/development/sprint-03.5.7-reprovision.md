# Sprint 03.5.7 — Reprovisionnement ciblé d'une session

## Objectif

Permettre de recréer intégralement l'environnement Docker d'un participant sans supprimer ni réimporter son participant, son groupe, son affectation au laboratoire ou son identifiant de session.

Cette action répond aussi au cas où le fichier Compose actuel diffère de la configuration avec laquelle la session avait été déployée.

## Comportement

- Nouvelle action CLI : `python -m ghde_labs session reprovision <session_id> --yes`.
- Nouvelle action Dashboard : **Recreate environment** / **Recréer l'environnement**.
- États autorisés dans le Dashboard : `READY`, `RUNNING`, `STOPPED`, `ERROR`, `DESTROYED`, `EXPIRED`.
- La confirmation destructive exige de saisir l'identifiant exact de la session.
- Le groupe, le participant, l'affectation, le lab versionné, l'identifiant de session et la date de création sont conservés.
- Les conteneurs, réseaux et volumes appartenant au projet Docker de cette session sont supprimés.
- Les images Docker partagées ne sont jamais supprimées.
- L'environnement est ensuite recréé avec le Compose actuel, puis les services attendus et leurs healthchecks sont vérifiés.
- L'état final est `RUNNING` et le hash Compose ainsi que les points d'accès sont actualisés.

## Sécurité du nettoyage

Le nom du projet Docker est recalculé à partir de l'UUID de session (`ghde-s-<uuid sans tirets>`). Le nettoyage ne s'appuie pas sur `docker compose down` ni sur la configuration Compose actuelle.

Avant toute suppression, le backend recherche les ressources portant le label Docker exact `com.docker.compose.project=<projet de session>`, inspecte chaque ressource et vérifie son label de propriété. Il supprime uniquement les conteneurs, réseaux et volumes dont le propriétaire correspond exactement au projet ciblé. En cas de propriété inattendue ou de ressource encore présente, l'opération s'arrête en erreur. Les images ne sont pas touchées.

La configuration Compose courante et toutes les images déclarées sont prévalidées avant la suppression. Si cette prévalidation échoue, l'ancien environnement reste intact. Si une erreur survient après le début du nettoyage, la session passe en `ERROR`, conserve le détail de l'erreur et peut être reprovisionnée de nouveau.

## Inspection et accès

`inspect` et `access` observent désormais les ressources par labels Docker, sans exiger que le hash Compose courant corresponde au hash déployé. L'API retourne `configuration_matches` et `configuration_error`.

Lorsque la configuration diffère, les ressources restent inspectables mais aucun ancien URL d'accès n'est retourné. Le Dashboard signale qu'un reprovisionnement est nécessaire pour appliquer la définition courante.

L'action `destroy` utilise également le nettoyage par labels et reste donc utilisable après une modification du fichier Compose.

## API Dashboard

L'endpoint existant est réutilisé :

`POST /api/v1/sessions/{session_id}/actions/reprovision`

Le corps JSON exige `confirm_session_id` égal à l'identifiant exact de la session. L'action passe par le même `OperationService` que les autres opérations. Le contrôle same-origin et l'en-tête `X-GHDE-Action: session-reprovision` restent obligatoires.

## Recette

1. Lancer `python -m unittest discover -s tests/unit -v`.
2. Dans le Dashboard, sélectionner une session `RUNNING` ou `STOPPED`.
3. Cliquer sur **Recreate environment** et confirmer avec l'ID exact.
4. Attendre la fin de l'opération et vérifier l'état `RUNNING`.
5. Vérifier les nouveaux liens dans **Inspect live**.
6. Refaire le test avec deux sessions du même lab : reprovisionner l'une ne doit pas affecter l'autre.
7. Modifier temporairement la configuration Compose dans un environnement de test : l'inspection doit rester disponible, signaler le mismatch et permettre un reprovisionnement si les images sont disponibles.
8. Vérifier qu'un échec de prévalidation des images n'efface pas l'ancien environnement.

## Résultats automatisés et limites

- 139 tests unitaires passent avec un simulateur de commandes Docker.
- Les tests couvrent le mismatch Compose, le nettoyage par labels, la conservation de l'affectation, l'isolation entre sessions, la confirmation destructive et les échecs de prévalidation.
- Ces tests ne remplacent pas une recette avec le vrai moteur Docker Desktop sous Windows. Aucun test de démon Docker réel n'a été exécuté dans cet incrément.
- Pas de migration SQLite : le schéma de base reste inchangé.

La recette automatisée inclut le cas p1 : état STOPPED en SQLite, ressources absentes du moteur Docker courant et divergence Compose. Le test vérifie la présence de l’action dans l’API et le JavaScript servi, ainsi que la reconstruction et la conservation des identifiants. Le JavaScript de la page Sessions est versionné dans son URL pour éviter le cache de la version précédente. Les invitations participant restent gérées séparément.
