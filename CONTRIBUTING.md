# Contribuer

## Organisation en binôme

1. Partir de `main` à jour :

   ```bash
   git checkout main
   git pull
   git checkout -b feature/nom-court
   ```

2. Coder **avec les tests** : chaque fonction publique a une docstring, des
   annotations de type et au moins un test (cas normal + cas d'erreur).
3. Vérifier en local avant de pousser :

   ```bash
   flake8 bujo tests app examples
   pydocstyle bujo app examples
   pytest --cov=bujo
   ```

4. Pousser et ouvrir une Pull Request :

   ```bash
   git add -A
   git commit -m "Ajout de la recherche par période"
   git push -u origin feature/nom-court
   ```

5. L'autre membre relit la PR. On fusionne quand la CI est verte.

## Règles

* Pas d'upload de fichiers par l'interface web de GitHub : il aplatit les
  dossiers. Toujours passer par `git add / commit / push`.
* Messages de commit à l'impératif ou au nom d'action, explicites
  (« Ajout de… », « Correction de… »).
* Une décision de conception importante = une fiche dans `docs/adr/`.
* Version : suivre [SemVer](https://semver.org/lang/fr/) et noter les
  changements dans `CHANGELOG.md`.
