# Maintenance, sauvegarde et mise à jour

## 1. Sauvegarder

Le dépôt Git contient le code, les manifestes et la documentation ; les données réelles runtime sont distinctes et ne doivent pas être poussées dans Git. Avant une opération destructive, une mise à niveau ou un changement de PC :

1. Prévenir les participants, leur demander d'enregistrer leurs fichiers.
2. Collect workspace pour les participants concernés et vérifier les captures. Exporter le ZIP et progression JSON, idéalement avec référence groupe/lab/date.
3. Arrêter dashboard et portail avec Ctrl+C ; attendre les opérations. Ne pas interrompre une collecte/diffusion.
4. Si nécessaire arrêter les sessions Docker après collecte. Copier le répertoire runtime entier dans un stockage protégé, ainsi que les manifestes/contenus de la version et le profil de déploiement. Copie à froid seulement pour cohérence métadonnées/blobs.
5. Conserver les exports séparément. N'exporter ni liens d'invitation ni données personnelles dans un dépôt public.

Exemple PowerShell (adapter le chemin, ne pas copier une base active) :

```powershell
$destination = Join-Path 'D:\GHDE-Backups' (Get-Date -Format 'yyyyMMdd-HHmmss')
New-Item -ItemType Directory -Path $destination -ErrorAction Stop | Out-Null
if (Test-Path .\runtime) { Copy-Item .\runtime (Join-Path $destination 'runtime') -Recurse -ErrorAction Stop }
Copy-Item .\labs (Join-Path $destination 'labs') -Recurse -ErrorAction Stop
Copy-Item .\config (Join-Path $destination 'config') -Recurse -ErrorAction Stop
```

Ces fichiers ne sont pas une sauvegarde automatique des conteneurs Docker, des comptes WebGoat ou des tables internes de Juice Shop. Aucune fonction actuelle de restauration intégrale d'un lab à l'identique sur un autre PC. La restauration des artefacts nécessite les blobs et DB correspondants.

## 2. Restaurer / changer de PC

Installer Python et Docker sur la nouvelle machine, recopier la version projet correspondante (sans ancienne .venv), préparer les images et recréer .venv. Tester une copie de la sauvegarde, hors production. Restaurer runtime uniquement lorsque les services sont arrêtés et après avoir sauvegardé toute base existante. Ne pas fusionner deux DB à la main.

Les ressources Docker de l'ancien hôte n'existent pas nécessairement sur le nouveau ; inspecter chaque session. Un état RUNNING ou STOPPED en DB ne prouve pas que le conteneur existe. Une recréation ciblée peut reconstituer l'environnement, pas les travaux individuels effacés. Les artefacts collectés restent exportables. Renouveler les invitations si l'origine de publication change.

## 3. Mise à jour du code

1. Arrêter les deux serveurs et sauvegarder le projet et runtime.
2. Extraire le patch à la racine (vérifier pyproject.toml et src/).
3. Refaire pip install -e ".[test]" seulement si code/dépendances modifiés ou nouvelle installation.
4. Lancer les tests unitaires avec -v, puis le test JS si Node disponible.
5. Si Dockerfile/éditeur dans image modifié, reconstruire l'image ciblée ; préparer la migration des anciennes sessions sans perdre leurs travaux.
6. Redémarrer les deux serveurs avec le même deployment. Actualiser le navigateur (Ctrl+F5 si version des assets).

La livraison 05.3.4.9 est exclusivement documentaire : ni stop obligatoire, ni migration, ni pip install ni rebuild Docker. Décompresser puis consulter docs/html/index.html. Sauvegarder tout fichier documentation local personnalisé avant écrasement.

## 4. CLI de contrôle

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m ghde_labs status
& $py -m ghde_labs session list
docker ps --filter 'label=com.docker.compose.service=workstation'
Get-ChildItem .\runtime\learning\artifacts -ErrorAction SilentlyContinue
```

Pour inspection ciblée :

```powershell
$sid = Read-Host 'UUID exact de session'
& $py -m ghde_labs session inspect $sid
& $py -m ghde_labs learning attempt-list $sid
```

Ne pas exécuter docker system prune -a --volumes ni supprimer l'ensemble runtime pour régler une seule session. Utiliser les fonctions de cleanup ciblées du manager. Les opérations destroy/reprovision/reset CLI exigent --yes ; à n'utiliser qu'après sauvegarde.

## 5. Rétention et confidentialité

Les participants, messages, artefacts, progrès et historique sont des données de formation. Définir une durée de conservation et un contrôle d'accès hôte, chiffrer le stockage si nécessaire. Une suppression via le dashboard peut archiver l'identité ; ce n'est pas une purge. Pas de procédure automatique de fusion, restauration granulaire, rotation des sauvegardes ni purge des données dans ce sprint. Tester la restauration régulièrement. Les licences et conditions de redistribution des images et contenus devront être vérifiées avant commercialisation.
