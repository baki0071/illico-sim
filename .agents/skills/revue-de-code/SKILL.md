---
name: revue-de-code
description: >-
  Effectue une relecture méthodique en lecture seule du code modifié (lisibilité, respect des rules, gestion d'erreurs, duplication et couverture de tests). Ne pas utiliser pour écrire de nouvelles fonctionnalités ni modifier des fichiers directement.
---

# Revue de Code

Utilisez cette compétence pour relire un module ou un ensemble de modifications sans modifier les fichiers.

## Grille de relecture

1. **Conformité aux Rules** :
   - Montants uniquement en entiers `*_cents` ?
   - Requêtes SQL paramétrées uniquement ?
   - Aucun secret ni donnée réelle ?
   - Vérifications JWT + RBAC + anti-IDOR sur chaque endpoint ?
2. **Qualité et maintenabilité** :
   - Fonctions courtes, responsabilité unique, pas de logique dupliquée.
   - Gestion explicite des erreurs (pas de `except Exception: pass`).
3. **Tests** :
   - Chaque nouveau comportement ou correctif dispose-t-il de tests `pytest` couvrant succès, erreurs et droits entre rôles ?
4. **Format du rapport** :
   - Classez les remarques par gravité : **Bloquant**, **Important**, **Mineur**, avec fichier et numéro de ligne exacts.
