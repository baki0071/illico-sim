---
name: securite-owasp
description: >-
  Applique la checklist OWASP sur Illico-Sim : injections SQL, validation Pydantic, limitation de débit, verrouillage, CORS strict, en-têtes HTTP, erreurs génériques, audit et zéro secret. Ne pas utiliser pour la mise en page CSS ou la rédaction de documentation fonctionnelle.
---

# Checklist Sécurité OWASP

Utilisez cette compétence pour auditer ou sécuriser le backend FastAPI et la configuration du projet.

## Checklist de contrôle

1. **Injections (SQLi / XSS)** :
   - Toutes les requêtes SQLite utilisent des paramètres liés (`?` / `:param`), zéro concaténation.
   - Validation stricte des types, longueurs et bornes via schémas Pydantic (`Field(gt=0, ...)`).
2. **Authentification & force brute** :
   - Limitation de débit sur `/auth/login` et validation de PIN.
   - Verrouillage temporaire (`locked_until`) et journalisation dans `login_events`.
3. **CORS et en-têtes de sécurité** :
   - `allow_origins` limité à `CORS_ORIGINS` (ex. `http://localhost:5173`), jamais `*` avec credentials.
   - Ajoutez un middleware posant `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` sur les réponses sensibles.
4. **Gestion des erreurs et journalisation** :
   - Messages d'erreur HTTP génériques (`"Identifiants invalides"`, `"Opération refusée"`) sans détail technique ni fuite d'existence de compte.
   - Journalisez les actions sensibles (gel/dégel, cash-in/cash-out, échecs critiques) dans `audit_log` sans jamais y écrire de mot de passe, PIN ou JWT.
5. **Hygiène du dépôt** :
   - Aucun secret en dur ; `.env` absent de Git ; `.env.example` uniquement factice.
