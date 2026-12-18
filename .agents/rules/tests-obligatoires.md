---
trigger: model_decision
description: "Appliquer lors de l'ajout ou modification d'un endpoint API, d'un service métier ou d'une règle d'autorisation backend."
---
# Tests obligatoires

- Toute nouvelle route FastAPI ou règle métier financière doit être accompagnée de tests `pytest` automatisés avant d'être considérée comme terminée.
- Chaque endpoint sensible doit être testé sur : le cas nominal, les entrées invalides (montant négatif/nul), l'idempotence et le refus d'accès entre rôles (tests anti-IDOR et RBAC 401/403).
