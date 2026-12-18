---
trigger: glob
globs:
  - "backend/**/*.py"
---
# Vérifications de droits côté serveur

- Chaque endpoint protégé doit vérifier côté serveur : la validité du JWT, le statut actif/non verrouillé de l'utilisateur, son rôle (`client`, `agent_pdv`, `admin`) et l'appartenance de la ressource ciblée (protection anti-IDOR).
- Ne faites jamais confiance à un rôle, `user_id` ou solde envoyé dans le corps ou les paramètres par le client : déduisez l'acteur du JWT vérifié côté serveur.
- Refusez par défaut (principe du moindre privilège) toute action non explicitement autorisée pour le rôle courant.
