-- ============================================================================
-- DataChat Control Plane Database Schema
-- Version: 0.1
-- Compatible with: MySQL 8.0+ / PostgreSQL 14+ (with minor dialect adaptations)
-- Purpose: Manages tenants, organizations, users, trials, DB connections,
--          versioned RAG knowledge packs, chat threads, queries, and audit logs.
-- ============================================================================

-- 1. ORGANIZATIONS (Tenant Metadata & Brand Theme)
CREATE TABLE IF NOT EXISTS organizations (
    id VARCHAR(36) PRIMARY KEY,
    legal_name VARCHAR(255) NOT NULL,
    registration_type ENUM('udyam', 'gstin', 'cin', 'pan', 'other') NOT NULL,
    registration_number VARCHAR(100) NOT NULL,
    -- Unique SHA-256 hash of (registration_type + normalized registration_number)
    identity_key VARCHAR(64) NOT NULL UNIQUE,
    verified BOOLEAN DEFAULT FALSE,
    org_type VARCHAR(50) DEFAULT 'msme',
    website_url VARCHAR(500),
    -- JSON string containing primary/accent colors, font, logo URL
    theme_config JSON,
    status ENUM('pending', 'trial', 'active', 'past_due', 'suspended', 'cancelled') DEFAULT 'trial',
    plan ENUM('trial', 'starter', 'growth', 'enterprise') DEFAULT 'trial',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_org_identity (identity_key),
    INDEX idx_org_status (status)
);

-- 2. USERS (Tenant Members & RBAC)
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('owner', 'admin', 'member') DEFAULT 'member',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    -- Email is unique per organization
    UNIQUE KEY uq_org_user_email (org_id, email),
    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
    INDEX idx_user_email (email)
);

-- 3. TRIALS (Anti-Trial Farming Tracker)
CREATE TABLE IF NOT EXISTS trials (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL UNIQUE,
    identity_key VARCHAR(64) NOT NULL UNIQUE,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL,
    status ENUM('trialing', 'converted', 'expired', 'cancelled') DEFAULT 'trialing',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
    INDEX idx_trial_identity (identity_key)
);

-- 4. DATABASE CONNECTIONS (Customer DB Credentials & Status)
CREATE TABLE IF NOT EXISTS database_connections (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL UNIQUE,
    dialect ENUM('mysql', 'postgresql', 'sqlite', 'sqlserver', 'bigquery') NOT NULL DEFAULT 'mysql',
    host VARCHAR(255) NOT NULL,
    port INT NOT NULL DEFAULT 3306,
    database_name VARCHAR(150) NOT NULL,
    username VARCHAR(150) NOT NULL,
    -- AES-256-GCM encrypted ciphertext + IV + authTag (never returned in API)
    password_cipher TEXT NOT NULL,
    read_only_verified BOOLEAN DEFAULT FALSE,
    ssl_enabled BOOLEAN DEFAULT FALSE,
    last_tested_at TIMESTAMP NULL,
    last_error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
);

-- 5. RAG CONTEXTS (Versioned Tenant Knowledge Packs)
CREATE TABLE IF NOT EXISTS rag_contexts (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL,
    version INT NOT NULL DEFAULT 1,
    is_active BOOLEAN DEFAULT FALSE,
    source_type ENUM('ddl_paste', 'ddl_file', 'drawio_erd', 'live_introspection') NOT NULL,
    source_hash VARCHAR(64) NOT NULL,
    -- Structured JSON knowledge pack extracted from DDL & ERD
    schema_json JSON NOT NULL,
    metrics_json JSON,
    ambiguity_rules_json JSON,
    rag_markdown MEDIUMTEXT NOT NULL,
    created_by VARCHAR(36),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_org_version (org_id, version),
    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
    INDEX idx_org_active_rag (org_id, is_active)
);

-- 6. CONVERSATIONS (Chat Threads)
CREATE TABLE IF NOT EXISTS conversations (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL,
    user_id VARCHAR(36) NOT NULL,
    title VARCHAR(255) DEFAULT 'New Analysis',
    rag_context_version INT NOT NULL,
    -- Serialized state machine JSON for in-flight clarification rounds
    state JSON,
    is_archived BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_conv_user (user_id),
    INDEX idx_conv_org (org_id)
);

-- 7. QUERIES (Execution History & Analytics)
CREATE TABLE IF NOT EXISTS queries (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL,
    conversation_id VARCHAR(36),
    user_id VARCHAR(36),
    rag_version INT,
    natural_language_question TEXT NOT NULL,
    outcome ENUM('ready', 'clarification_requested', 'blocked_by_validator', 'db_error', 'rate_limited') NOT NULL,
    intent_spec JSON,
    generated_sql TEXT,
    row_count INT DEFAULT 0,
    duration_ms FLOAT DEFAULT 0.0,
    llm_key_id VARCHAR(50),
    validator_reason VARCHAR(255),
    error_message TEXT,
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
    INDEX idx_queries_org_time (org_id, executed_at),
    INDEX idx_queries_outcome (outcome)
);

-- 8. SUBSCRIPTIONS & BILLING (Razorpay / Stripe)
CREATE TABLE IF NOT EXISTS subscriptions (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL UNIQUE,
    plan ENUM('starter', 'growth', 'enterprise') NOT NULL,
    status ENUM('active', 'past_due', 'suspended', 'cancelled') DEFAULT 'active',
    provider ENUM('razorpay', 'stripe') DEFAULT 'razorpay',
    provider_subscription_id VARCHAR(255) UNIQUE,
    current_period_start TIMESTAMP NOT NULL,
    current_period_end TIMESTAMP NOT NULL,
    cancel_at_period_end BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
);

-- 9. PAYMENTS (Transactions)
CREATE TABLE IF NOT EXISTS payments (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL,
    subscription_id VARCHAR(36),
    provider_payment_id VARCHAR(255) NOT NULL UNIQUE,
    amount_in_cents INT NOT NULL, -- in paise / smallest unit
    currency VARCHAR(10) DEFAULT 'INR',
    status ENUM('captured', 'failed', 'refunded') NOT NULL,
    invoice_url VARCHAR(500),
    paid_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
    INDEX idx_payment_org (org_id)
);

-- 10. AUDIT LOGS (Append-Only Event Trail)
CREATE TABLE IF NOT EXISTS audit_logs (
    id VARCHAR(36) PRIMARY KEY,
    org_id VARCHAR(36) NOT NULL,
    user_id VARCHAR(36),
    action VARCHAR(100) NOT NULL, -- e.g., 'db_connection_updated', 'rag_version_activated'
    entity_type VARCHAR(50) NOT NULL,
    entity_id VARCHAR(36),
    metadata JSON,
    ip_address VARCHAR(45),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_org_time (org_id, created_at)
);
