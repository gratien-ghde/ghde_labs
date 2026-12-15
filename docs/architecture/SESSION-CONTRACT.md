# Contrat de session — prototype v0.3

Un lab est une définition versionnée. Une session associe un utilisateur opaque, un lab/version, un backend et des ressources attribuées. Une session n'est pas un participant global : un utilisateur peut avoir plusieurs labs ou tentatives.

## Métadonnées

`session_id` (UUID opaque), `owner_id`, `lab_id`, `lab_version`, `backend`, `state`, `created_at`, `expires_at`, `runtime_quota_seconds`, `runtime_used_seconds`, `resource_refs`, `network_allocation`, `access_ref`. Ne pas placer le nom ou le mot de passe utilisateur dans les labels Docker ni dans les journaux.

## Interface backend à implémenter

| Opération | Résultat attendu |
|---|---|
| provision | Réserve les ressources, crée la session, vérifie la santé |
| start | Démarre sans recréer les données conservées |
| stop | Arrête, conserve les données autorisées, révoque l'accès actif |
| reset | Réinitialise l'état technique défini ; action explicite et destructive |
| destroy | Révoque, supprime uniquement les ressources attribuées, libère les allocations |
| inspect | État observé, santé et consommation ; aucune donnée secrète |
| access | Référence d'accès opaque et temporaire, après contrôle des droits |

États : NEW → PROVISIONING → READY → RUNNING ↔ STOPPED. ERROR et EXPIRED sont possibles ; DESTROYED est terminal. RESETTING et DESTROYING sont des états transitoires. Les transitions sont persistées ; les requêtes répétées sont idempotentes, les opérations concurrentes verrouillées par session. Prévoir rollback, réconciliation des orphelins et délais maximaux. La durée d'accès commercial est distincte du quota d'exécution. Le reset ne restaure pas le quota et ne doit pas effacer les résultats Moodle sans décision explicite.

Le modèle de session, le stockage SQLite, la CLI et le backend Docker local sont implémentés dans le prototype. Le premier dashboard HTTP est en lecture seule et local. Les quotas, expirations, références d'accès opaques, réconciliation des orphelins et contrôle d'accès distant restent à développer avant production.
