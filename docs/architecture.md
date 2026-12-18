# Architecture — Illico-Sim

> **Avertissement pédagogique** : Illico-Sim est une simulation éducative d'un portefeuille mobile. Toutes les données, identités, agences et transactions sont **100 % fictives**. Aucun vrai paiement ni aucune marque réelle ne sont utilisés.

---

## 1. Stack technique

- **Frontend** : React + Vite (`frontend/`)
- **Backend** : Python + FastAPI (`backend/`)
- **Base de données** : SQLite (`docs/schema.sql`, fichier local ignoré par Git)
- **Tests** : `pytest` (`tests/`)

---

## 2. Rôles et comptes de démonstration prévus

| Rôle | Quantité démo | Périmètre d'action |
| :--- | :---: | :--- |
| `client` | 3 | Connexion + PIN, consultation de son propre solde, envoi P2P, génération de code de retrait, recharge de crédit simulée, historique personnel. |
| `agent_pdv` | 2 | Connexion + PIN, dépôt (`cash-in`) vers un compte client, validation d'un code temporaire pour retrait (`cash-out`). |
| `admin` | 1 | Connexion + PIN, liste des comptes, gel/dégel (`active` <-> `frozen`), consultation de `audit_log`. |

*Note : les identifiants de démo et leurs hachages Argon2 seront générés uniquement par un script de seed local en développement, sans aucun secret réel commité dans le dépôt.*

---

## 3. Périmètre MVP (8 fonctionnalités)

1. **Connexion + PIN** (JWT courte durée + verrouillage après échecs répétés).
2. **Solde** (lecture strictement limitée au propriétaire du compte).
3. **Envoi d'argent P2P** (écriture atomique SQLite + `idempotency_key`).
4. **Dépôt via agent (`cash-in`)**.
5. **Retrait via agent (`cash-out`)** via code temporaire haché (`withdrawal_codes`).
6. **Recharge de crédit simulée** (débit vers un compte technique `system_airtime`).
7. **Historique des transactions** (filtré côté serveur par `account_id` autorisé).
8. **Administration** (liste des comptes, gel/dégel journalisé dans `audit_log`, consultation de l'audit).

---

## 4. Choix de modélisation et invariants de sécurité

- **Argent en centimes (`*_cents`)** : tous les soldes, montants et frais sont des `INTEGER` en SQLite et `int` en Python ; jamais de flottants.
- **Contraintes SGBD** : `CHECK (montant_cents > 0)` et `CHECK (solde_cents >= 0)` empêchent tout montant nul/négatif ou solde négatif.
- **Atomicité et idempotence** : les transferts/retraits/dépôts s'exécutent dans une transaction `BEGIN IMMEDIATE` avec `reference` unique et `idempotency_key` unique par `(created_by_user_id, account_id)`.
- **Hachage fort** : mots de passe et PIN hachés avec **Argon2** dans `users` ; codes de retrait hachés dans `withdrawal_codes`.
- **RBAC et anti-IDOR côté serveur** : l'acteur est toujours extrait du JWT vérifié côté serveur, jamais d'un paramètre client.
- **SQL paramétré uniquement** : zéro concaténation de chaînes SQL.
- **Phase 2 (différée)** : les tables anti-fraude `events`, `alerts`, `incidents` et `agent_actions` sont volontairement écartées du MVP.
