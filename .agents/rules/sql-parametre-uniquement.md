---
trigger: glob
globs:
  - "backend/**/*.py"
  - "tests/**/*.py"
  - "docs/**/*.sql"
---
# Aucune requête SQL concaténée

- Utilisez exclusivement des requêtes SQL paramétrées (`?` ou `:param` avec SQLite).
- Interdiction formelle de construire une requête SQL par concaténation (`+`), interpolation (`f"..."`), `.format(...)` ou `%`.
- Validez les noms de colonnes de tri ou filtres dynamiques via une liste blanche explicite côté serveur.
