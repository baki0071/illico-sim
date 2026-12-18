---
trigger: always_on
---
# Argent exclusivement en centimes

- Représentez tout montant monétaire par un entier strict en centimes (`*_cents`, type `INTEGER` en SQLite, `int` en Python).
- N'utilisez jamais `float`, `REAL` ou `DOUBLE` pour calculer ou stocker de l'argent.
- Vérifiez toujours que les montants d'opération sont strictement positifs (`montant_cents > 0`) et les soldes non négatifs (`solde_cents >= 0`).
- La conversion en unité affichable (ex. division par 100) se fait uniquement au moment du rendu frontend.
