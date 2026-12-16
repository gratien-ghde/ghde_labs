# Installation sur le dépôt existant (Windows)

Ce ZIP contient le code directement à sa racine, sans dossier parent. Arrêter le Dashboard et le portail participant avant extraction. Sauvegarder le dépôt et runtime. Le ZIP ne contient aucune base SQLite, aucun environnement virtuel ni cache Python.

```powershell
cd C:\dev\ghde_labs
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\ghde_labs-reprovision-corrige.zip" -DestinationPath (Get-Location).Path -Force
$py = ".\.venv\Scripts\python.exe"
& $py -m ghde_labs session reprovision --help
& $py -m unittest discover -s tests/unit -v
& $py -m ghde_labs dashboard
```

Dans Sessions, sélectionner une session RUNNING, STOPPED ou ERROR et cliquer sur Recreate environment. Confirmer l'identifiant affiché. Les données du lab sont supprimées. Les autres sessions ne sont pas modifiées. Le moteur Docker actif doit être celui prévu pour cette instance; les ressources sur un ancien PC ne sont pas supprimées à distance. Le lab doit toujours être au même numéro de version et ses images doivent être disponibles localement.

Tests exécutés sur Python 3.13.5 avec simulation Docker : 139 réussis. Vérification syntaxique JavaScript réussie. Python 3.15 et Docker Desktop réel à vérifier localement.
