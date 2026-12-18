---
name: auth-rbac-fastapi
description: >-
  Implémente l'authentification FastAPI (hachage Argon2, JWT courte durée), la vérification du PIN, le contrôle RBAC (client, agent_pdv, admin) et la protection anti-IDOR. Ne pas utiliser pour l'interface React ni pour la logique pure du ledger SQLite.
---

# Authentification et RBAC FastAPI

Utilisez cette compétence pour les routes d'authentification, les dépendances FastAPI et le contrôle d'accès par rôle.

## Procédure

1. **Hachage des secrets utilisateur** :
   - Hachez mots de passe et codes PIN avec **Argon2** (`argon2-cffi` / `pwdlib[argon2]`), jamais en clair ni en SHA/MD5.
   - Stockez séparément `password_hash` et `pin_hash` dans `users`.
2. **Gestion des échecs et verrouillage** :
   - Enregistrez chaque tentative dans `login_events`.
   - Incrémentez `failed_login_attempts` / `failed_pin_attempts` et positionnez `locked_until` au-delà du seuil configuré ; remettez à zéro après succès.
3. **JWT à courte durée** :
   - Signez les jetons avec `JWT_SECRET_KEY` (issu de `.env`), algorithme explicite (`HS256`), durée courte (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15`), claims minimaux (`sub`, `role`, `exp`, `iat`).
4. **Dépendances RBAC et anti-IDOR** :
   - Créez `get_current_user` (vérifie JWT + compte actif et non verrouillé en base) et `require_roles(*roles)`.
   - Pour tout accès à un compte/historique, vérifiez côté serveur que la ressource appartient à `current_user` (ou que le rôle est `admin` sur les routes admin dédiées).
5. **Vérification** :
   - Testez qu'un `client` reçoit `403` sur les routes `agent_pdv`/`admin` et ne peut ni lire ni débiter le compte d'un autre client.
