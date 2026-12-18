---
name: modelisation-ledger-sqlite
description: >-
  Conçoit et implémente des opérations de ledger atomiques en SQLite (montants en centimes, contraintes CHECK, BEGIN IMMEDIATE et idempotency_key). Ne pas utiliser pour les composants React, le CSS ou l'authentification HTTP.
---

# Modélisation Ledger SQLite

Utilisez cette compétence pour toute opération qui modifie un solde ou écrit dans `transactions` et `withdrawal_codes`.

## Procédure

1. **Vérifier les prérequis** :
   - Activez `PRAGMA foreign_keys = ON;` à l'ouverture de chaque connexion SQLite.
   - Travaillez uniquement avec des entiers `*_cents` (`montant_cents > 0`, `frais_cents >= 0`, `solde_cents >= 0`).
2. **Garantir l'idempotence** :
   - Exigez une `idempotency_key` fournie par le client pour tout transfert, dépôt, retrait ou recharge.
   - Avant de débiter/créditer, recherchez si `idempotency_key` existe déjà dans `transactions` ; si oui, renvoyez la transaction existante sans modifier les soldes.
3. **Exécuter la transaction atomiquement** :
   - Ouvrez une transaction exclusive d'écriture (`BEGIN IMMEDIATE`) pour éviter les conditions de concurrence (double dépense).
   - Vérifiez le statut du/des comptes (`status = 'active'`) et la suffisance du solde (`solde_cents >= montant_cents + frais_cents`).
   - Mettez à jour les soldes puis insérez les lignes de `transactions` avec `reference` unique, `counterparty_account_id`, `frais_cents` et `solde_apres_cents`.
   - Validez par `COMMIT` ou annulez par `ROLLBACK` en cas d'erreur.
4. **Vérification** :
   - Vérifiez que la somme algébrique des mouvements correspond au `solde_apres_cents` final et qu'un second appel avec la même `idempotency_key` ne modifie pas le solde.
