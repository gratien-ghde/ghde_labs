# Sprint 05.3.5.2.1 — Correctif du détail et de la publication

Appliquer sur la version 05.3.5.2 (patch 05.3.5.1-2 déjà installé). Arrêter le dashboard et le portail participant. Depuis la racine :

```powershell
Expand-Archive "$env:USERPROFILE\Downloads\ghde_labs-sprint05.3.5.2.1-evaluation-detail-hotfix.zip" -DestinationPath . -Force
$py = ".\.venv\Scripts\python.exe"
& $py -m unittest discover -s tests/unit -v
```

Démarrer les deux serveurs comme précédemment, dans deux consoles, avec .\start-dashboard.ps1 et .\start-participant-portal.ps1. Faire Ctrl+F5 dans le navigateur.

Dans Learning, cliquer Results sur le participant, puis View details sur le dernier résultat dans Evaluation history. Le résultat s'ouvre immédiatement sous cette ligne. Si le résultat est complet, courant et non publié : Validate result avec feedback facultatif, ensuite Publish result. Si le résultat est bloqué, le motif s'affiche dans le détail ; si la lecture échoue, un bouton Retry details est disponible. View details devient Hide details.

Il n'est pas nécessaire de refaire les évaluations enregistrées uniquement parce que l'ancienne observation Docker ne possédait pas d'identifiant. Si la preuve, le barème ou les objectifs ont effectivement changé, le système demande toujours une nouvelle évaluation. Les anciennes observations ne possèdent pas de comparaison d'ID ; les prochaines opérations de cycle de vie enregistrent cet ID pour rendre la vérification possible. Une absence d'ID n'est plus assimilée à un remplacement.

Aucun changement des images, du manifeste Compose ou des tables SQLite. Ne pas détruire ou reprovisionner les sessions pour ce correctif.

Test frontend facultatif (Node.js) :

```powershell
node tests/js/test_evaluation_history.cjs
```
