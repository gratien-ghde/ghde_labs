# Installation / recette — 05.4.2.13.4

Ce patch formalise la validation du mapping, sans activer la notation.

1. Sauvegarder le projet.
2. Extraire le patch cumulatif à la racine du projet en conservant l'arborescence.
3. Aucun rebuild Docker ni migration n'est requis pour cette livraison documentaire.
4. Sur une session Juice Shop 20.2.0 RUNNING :

```powershell
python -m ghde_labs learning coding-discover $p1 | Tee-Object -FilePath .\coding-discovery-p1.json
```

5. Compléter `juice-shop-20.2.0-validation-template.json` en comparant les états affichés dans l'interface réelle du même conteneur.
6. Ne pas activer de notation réelle : le verrou reste volontairement en place.

Tests ciblés exécutés avec succès :

```powershell
$env:PYTHONPATH = "src;tests/unit"
python -m unittest test_sprint054211_coding_discovery test_sprint054212_coding_observations test_sprint054213_coding_evaluator -v
```

La validation du mapping runtime n'est pas acquise par ces tests unitaires : elle exige les preuves UI décrites dans `SPRINT-05.4.2.13.4-validation.md`.
