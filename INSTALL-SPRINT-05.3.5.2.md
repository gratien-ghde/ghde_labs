# Installation et recette — Sprint 05.3.5.1–2

Ce patch différentiel s'applique à GHDE-Labs 05.3.4.10. Il contient le socle d'évaluation et le premier évaluateur Juice Shop. Il ne contient pas les évaluateurs de code, fichiers/configurations, les grilles manuelles, les composites ou le connecteur Moodle.

## 1. Installation (Windows / PowerShell)

Arrêter le dashboard et le serveur participant (Ctrl+C dans chaque console). Depuis la racine du projet, sauvegarder le répertoire runtime (base SQLite + blobs) lorsque les processus sont arrêtés. Préserver également les fichiers personnels de configuration et les modifications locales dans les fichiers du patch.

```powershell
Set-Location C:\dev\ghde_labs
Expand-Archive "$env:USERPROFILE\Downloads\ghde_labs-sprint05.3.5.1-2-evaluation-patch.zip" -DestinationPath . -Force
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -e ".[test]"
& $py -m unittest discover -s tests/unit -v
```

Si le projet est déjà installé en mode editable et les dépendances disponibles (poste sans Internet), la commande pip est facultative. Adapter le chemin du projet si nécessaire. Pour un nouvel environnement, créer le venv avec la version Python déjà utilisée pour GHDE-Labs. Les seules nouvelles tables SQLite sont additives et initialisées automatiquement au besoin ; aucun script de migration, rebuild d'image, destroy ou reprovision n'est nécessaire.

## 2. Redémarrage

Dans deux consoles PowerShell ouvertes depuis la racine :

```powershell
.\start-dashboard.ps1
```

```powershell
.\start-participant-portal.ps1
```

Les lanceurs existants restent inchangés. Conserver le même profil de déploiement que précédemment. Pour la recette locale, les ports par défaut sont 8765 et 8766. Rafraîchir les pages navigateur (Ctrl+F5).

## 3. Recette fonctionnelle

1. **Lab catalog → GHDE-APPSEC-001 → Evaluation** : vérifier les défauts (Weighted difficulty, poids 1–6, seuil 70%). Tester Equal et Custom puis régler le barème voulu. Le seuil peut être désactivé.
2. **Groups → groupe → participant → Configure assigned APPSEC** : sélectionner des objectifs Juice Shop dans le catalogue réel. Avec **Configure evaluation**, vérifier l'héritage puis personnaliser le barème d'un participant. La règle peut également être modifiée depuis Learning.
3. Démarrer le lab et résoudre des challenges dans l'environnement de ce participant. Sur le portail, Actualiser la progression : les challenges doivent être actualisés sans intervention formateur ; la note publiée ne change pas.
4. **Learning → groupe et APPSEC → Evaluation** : sélectionner un participant ou plusieurs, puis Evaluate / Evaluate selected. Une nouvelle collecte officielle est réalisée pour chaque session démarrée. Attendre la fin de l'opération.
5. Ouvrir Results, Evaluation history / View details. Vérifier le détail des challenges, le calcul des points, la date de collecte, l'état draft. Exemple : poids 1 et 2, seul le premier résolu → 33,33 %.
6. Sur le portail participant, vérifier qu'aucune nouvelle note n'est visible tant que le brouillon n'est pas publié. Dans Learning, renseigner un feedback facultatif, cliquer Validate result, puis Publish result et confirmer. Actualiser Mon évaluation côté participant.
7. Modifier le barème spécifique du participant et relancer Evaluate. L'ancienne version publiée reste visible jusqu'à la publication d'une nouvelle version. Vérifier dans l'historique que son résultat initial est inchangé.
8. Vérifier l'absence de score lorsqu'un objectif sélectionné est indisponible ou que la collecte échoue. Un score 0 % signifie un résultat complet avec aucun point, pas une erreur.

## 4. Contrat et limites

Le fichier labs/GHDE-APPSEC-001/evaluation.yaml contient la règle de référence. Les réglages du dashboard sont révisés dans SQLite et ne modifient pas le YAML. Le mode autonome exige une règle individuelle explicite avant provisionnement, verrouillée après NEW ; pas de workflow commercial automatique dans ce sprint. La validation et publication sont individuelles, même si le calcul peut être réalisé en lot. La note reflète la preuve normalisée de l'instance de formation, pas un mécanisme anti-fraude.

Documentation : docs/html/architecture.html, docs/html/administrateur-formateur.html, docs/html/participant.html.

Le test réel de la chaîne Docker et des deux interfaces dans votre navigateur reste à exécuter. Les tests Python utilisent des runtimes simulés.
