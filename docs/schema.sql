-- ============================================================================
-- Illico-Sim : Schéma SQLite MVP (Simulation pédagogique de portefeuille mobile)
-- Données 100 % fictives. Aucun vrai paiement.
-- Tous les montants monétaires sont stockés en entiers stricts (centimes : *_cents).
--
-- Périmètre Phase 2 (NON implémenté ici, mis de côté volontairement) :
--   events, alerts, incidents, agent_actions (couche anti-fraude ultérieure).
-- ============================================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- 1. Agences / Points de service fictifs
CREATE TABLE IF NOT EXISTS agences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nom TEXT NOT NULL,
    ville TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

-- 2. Utilisateurs et authentification RBAC (client, agent_pdv, admin)
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (username = lower(username)),
    email TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (email = lower(email)),
    role TEXT NOT NULL CHECK (role IN ('client', 'agent_pdv', 'admin')),
    password_hash TEXT NOT NULL, -- Argon2id obligatoire
    pin_hash TEXT NOT NULL,      -- Argon2id obligatoire
    failed_login_attempts INTEGER NOT NULL DEFAULT 0
        CHECK (typeof(failed_login_attempts) = 'integer' AND failed_login_attempts >= 0),
    failed_pin_attempts INTEGER NOT NULL DEFAULT 0
        CHECK (typeof(failed_pin_attempts) = 'integer' AND failed_pin_attempts >= 0),
    locked_until TEXT,           -- Horodatage ISO-8601 UTC si verrouillé
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

-- 3. Profils clients / agents fictifs rattachés aux utilisateurs
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    agence_id INTEGER,
    nom TEXT NOT NULL,
    prenom TEXT NOT NULL,
    telephone TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT,
    FOREIGN KEY (agence_id) REFERENCES agences (id) ON DELETE SET NULL
);

-- 4. Comptes portefeuille (solde strictement entier en centimes >= 0)
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER,
    agence_id INTEGER,
    account_number TEXT NOT NULL UNIQUE COLLATE NOCASE,
    account_type TEXT NOT NULL DEFAULT 'client_wallet'
        CHECK (account_type IN ('client_wallet', 'agent_float', 'system_airtime')),
    solde_cents INTEGER NOT NULL DEFAULT 0
        CHECK (typeof(solde_cents) = 'integer' AND solde_cents >= 0),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'frozen', 'closed')),
    currency TEXT NOT NULL DEFAULT 'CDF' CHECK (currency = 'CDF'),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (
        (account_type = 'client_wallet' AND customer_id IS NOT NULL AND agence_id IS NULL)
        OR (account_type = 'agent_float' AND customer_id IS NULL AND agence_id IS NOT NULL)
        OR (account_type = 'system_airtime' AND customer_id IS NULL AND agence_id IS NULL)
    ),
    FOREIGN KEY (customer_id) REFERENCES customers (id) ON DELETE RESTRICT,
    FOREIGN KEY (agence_id) REFERENCES agences (id) ON DELETE RESTRICT
);

-- 5. Grand livre des transactions (append-only, montants strictement entiers > 0)
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reference TEXT NOT NULL UNIQUE,
    idempotency_key TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('p2p_send', 'cash_in', 'cash_out', 'airtime_topup')),
    account_id INTEGER NOT NULL,
    counterparty_account_id INTEGER,
    montant_cents INTEGER NOT NULL
        CHECK (typeof(montant_cents) = 'integer' AND montant_cents > 0),
    frais_cents INTEGER NOT NULL DEFAULT 0
        CHECK (typeof(frais_cents) = 'integer' AND frais_cents >= 0),
    solde_apres_cents INTEGER NOT NULL
        CHECK (typeof(solde_apres_cents) = 'integer' AND solde_apres_cents >= 0),
    status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'failed', 'reversed')),
    description TEXT,
    created_by_user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (counterparty_account_id IS NULL OR counterparty_account_id != account_id),
    UNIQUE (created_by_user_id, account_id, idempotency_key),
    FOREIGN KEY (account_id) REFERENCES accounts (id) ON DELETE RESTRICT,
    FOREIGN KEY (counterparty_account_id) REFERENCES accounts (id) ON DELETE RESTRICT,
    FOREIGN KEY (created_by_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

-- 6. Codes temporaires de retrait via agent PDV (code stocké haché uniquement)
CREATE TABLE IF NOT EXISTS withdrawal_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL,
    code_hash TEXT NOT NULL,
    montant_cents INTEGER NOT NULL
        CHECK (typeof(montant_cents) = 'integer' AND montant_cents > 0),
    expires_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'used', 'expired', 'cancelled')),
    used_by_agent_user_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    used_at TEXT,
    FOREIGN KEY (account_id) REFERENCES accounts (id) ON DELETE RESTRICT,
    FOREIGN KEY (used_by_agent_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

-- 7. Événements de connexion et vérifications PIN (append-only)
CREATE TABLE IF NOT EXISTS login_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    identifier_attempted TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (
        event_type IN ('login_success', 'login_failed', 'pin_success', 'pin_failed', 'account_locked')
    ),
    ip_address TEXT,
    user_agent TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
);

-- 8. Journal d'audit administratif et opérations critiques (append-only)
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id INTEGER,
    details_json TEXT CHECK (details_json IS NULL OR json_valid(details_json)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    FOREIGN KEY (actor_user_id) REFERENCES users (id) ON DELETE RESTRICT
);

-- Immuabilité des journaux comptables, d'audit et de connexion
CREATE TRIGGER IF NOT EXISTS trg_transactions_no_update
BEFORE UPDATE ON transactions
BEGIN
    SELECT RAISE(ABORT, 'transactions est en ajout seul (immuable)');
END;

CREATE TRIGGER IF NOT EXISTS trg_transactions_no_delete
BEFORE DELETE ON transactions
BEGIN
    SELECT RAISE(ABORT, 'transactions est en ajout seul (suppression interdite)');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log est en ajout seul (immuable)');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log est en ajout seul (suppression interdite)');
END;

CREATE TRIGGER IF NOT EXISTS trg_login_events_no_update
BEFORE UPDATE ON login_events
BEGIN
    SELECT RAISE(ABORT, 'login_events est en ajout seul (immuable)');
END;

CREATE TRIGGER IF NOT EXISTS trg_login_events_no_delete
BEFORE DELETE ON login_events
BEGIN
    SELECT RAISE(ABORT, 'login_events est en ajout seul (suppression interdite)');
END;

-- Index de performance
CREATE INDEX IF NOT EXISTS idx_accounts_customer ON accounts (customer_id);
CREATE INDEX IF NOT EXISTS idx_transactions_account_created ON transactions (account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_counterparty ON transactions (counterparty_account_id);
CREATE INDEX IF NOT EXISTS idx_withdrawal_codes_account_status ON withdrawal_codes (account_id, status);
CREATE INDEX IF NOT EXISTS idx_login_events_user_created ON login_events (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_login_events_identifier_created ON login_events (identifier_attempted, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_created ON audit_log (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_actor_created ON audit_log (actor_user_id, created_at DESC);
