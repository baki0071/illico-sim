---
name: mise-a-jour-documentation
description: >-
  Met à jour docs/architecture.md et docs/schema.sql pour refléter fidèlement l'architecture, les endpoints, les rôles et les contraintes validées du projet. Ne pas utiliser pour modifier le code applicatif Python/React ni exécuter des tests.
---

# Mise à jour de la Documentation

Utilisez cette compétence lorsque le schéma de base de données, les routes API ou l'architecture évoluent.

## Procédure

1. **Synchroniser le schéma** :
   - Vérifiez que `docs/schema.sql` correspond exactement aux tables, colonnes, contraintes `CHECK`, clés étrangères et index utilisés par le backend.
2. **Synchroniser `docs/architecture.md`** :
   - Mettez à jour la liste des endpoints, les permissions par rôle (`client`, `agent_pdv`, `admin`), les flux critiques (dépôt, retrait par code, P2P, gel/dégel) et les choix de sécurité.
3. **Contrôle final** :
   - Assurez-vous qu'aucun secret réel ni donnée personnelle réelle n'apparaît dans `docs/`.
   - Vérifiez que les chemins de fichiers cités existent bien dans le dépôt.
