---
trigger: always_on
---
# Aucun secret dans le code ou Git

- Ne placez jamais de clé JWT, mot de passe réel, hash de production, clé API ou jeton dans le code source, les tests ou la documentation.
- Chargez toute configuration sensible depuis les variables d'environnement (`.env` local ignoré par Git).
- Le fichier `.env.example` ne doit contenir que des valeurs factices préfixées par `CHANGE_ME_`.
- Côté frontend (`frontend/`), n'exposez jamais de secret (y compris via `VITE_*`).
