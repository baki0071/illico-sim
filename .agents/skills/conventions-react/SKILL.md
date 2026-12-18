---
name: conventions-react
description: >-
  Structure l'interface React + Vite (gestion des états, formulaires contrôlés, formatage des centimes, gestion d'erreurs génériques sans secret côté client). Ne pas utiliser pour la logique SQLite, les endpoints FastAPI ou le RBAC serveur.
---

# Conventions React (Illico-Sim)

Utilisez cette compétence pour développer ou structurer les pages et composants dans `frontend/src/`.

## Procédure

1. **Zéro secret et zéro confiance côté client** :
   - Ne stockez jamais de clé secrète ou logique de validation de droits critique comme unique barrière dans React (le serveur fait toujours foi).
   - N'utilisez aucune variable `VITE_*` contenant un secret.
2. **Manipulation des montants** :
   - Créez un utilitaire unique dans `frontend/src/utils/` pour formater les `*_cents` à l'affichage et convertir proprement la saisie utilisateur en entier centimes avant envoi à l'API (sans erreur d'arrondi flottant).
3. **États et formulaires** :
   - Gérez explicitement les 4 états sur chaque appel API : chargement (`loading`), succès, vide (`empty`), erreur (message générique sûr).
   - Désactivez le bouton de soumission pendant la requête et générez une `idempotency_key` (UUID v4) par intention d'opération afin d'éviter les doubles soumissions au clic.
4. **Identité visuelle pédagogique** :
   - Mentionnez clairement qu'il s'agit d'une simulation pédagogique avec données fictives ; aucun logo ni nom de marque réel.
