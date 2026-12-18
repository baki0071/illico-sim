---
name: tests-api-pytest
description: >-
  Rédige et exécute des tests d'intégration pytest sur FastAPI et SQLite (cas nominaux, atomicité, idempotence et tests d'autorisation entre rôles). Ne pas utiliser pour les composants UI React ni pour modifier directement le schéma SQL de référence.
---

# Tests API Pytest

Utilisez cette compétence pour créer ou exécuter les tests backend dans `tests/`.

## Procédure

1. **Isolation des tests** :
   - Utilisez une base SQLite temporaire par test (ou fixture dédiée dans `tests/conftest.py`) initialisée depuis `docs/schema.sql`, jamais la base de développement.
   - Créez des fixtures distinctes pour les 3 rôles (`client_1`, `client_2`, `agent_pdv_1`, `admin_1`).
2. **Couverture obligatoire par fonctionnalité** :
   - **Nominal** : statut HTTP attendu, solde exact en centimes avant/après, ligne écrite dans `transactions`.
   - **Validation & invariants** : montant `<= 0`, solde insuffisant, compte gelé (`frozen`), code de retrait expiré ou déjà utilisé.
   - **Idempotence** : deux requêtes identiques avec la même `idempotency_key` ne débitent qu'une seule fois.
   - **Autorisations (RBAC + anti-IDOR)** : vérifier que `client_1` ne peut ni consulter ni débiter `client_2`, que `client` ne peut appeler les routes `agent_pdv` ou `admin` (`403`), et qu'un appel non authentifié renvoie `401`.
3. **Vérification** :
   - Exécutez `pytest` dans le répertoire du projet (après explication préalable à l'utilisateur) et vérifiez 0 échec et 0 test ignoré.
