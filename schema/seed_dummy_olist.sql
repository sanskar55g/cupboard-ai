-- ============================================================================
-- Seed Dummy Organization: Olist E-Commerce
-- Run this in your Control Plane Database to insert Olist with your read-only DB user
-- ============================================================================

-- 1. Insert Dummy Organization (Olist)
INSERT INTO organizations (
    id,
    legal_name,
    registration_type,
    registration_number,
    identity_key,
    verified,
    org_type,
    website_url,
    theme_config,
    status,
    plan,
    created_at
) VALUES (
    'org_olist_001',
    'Olist Servicos de Tecnologia S.A.',
    'udyam',
    'UDYAM-KA-03-0099887',
    -- SHA-256 of 'udyam:UDYAM-KA-03-0099887'
    'c6587c6981cf0506bb803b9b47e2213768fb714d6428c03e30fbb8d6411516e8',
    TRUE,
    'msme',
    'https://olist.com',
    '{"primaryColor": "#ff6b00", "accentColor": "#002b49", "font": "Inter", "logoUrl": "https://olist.com/logo.png"}',
    'active',
    'growth',
    NOW()
) ON DUPLICATE KEY UPDATE legal_name = VALUES(legal_name);

-- 2. Insert Admin / Owner User
INSERT INTO users (
    id,
    org_id,
    full_name,
    email,
    password_hash,
    role,
    is_active,
    created_at
) VALUES (
    'usr_olist_admin_001',
    'org_olist_001',
    'Olist Admin',
    'admin@olist.com',
    '$2a$10$wTK/p6M8L9Gz9V0x9mE9EuN8oP7Q6R5S4T3U2V1W0X9Y8Z7A6B5C', -- Mock bcrypt hash
    'owner',
    TRUE,
    NOW()
) ON DUPLICATE KEY UPDATE email = VALUES(email);

-- 3. Insert Trial Record (Active / 30-day window)
INSERT INTO trials (
    id,
    org_id,
    identity_key,
    started_at,
    expires_at,
    status
) VALUES (
    'trl_olist_001',
    'org_olist_001',
    'c6587c6981cf0506bb803b9b47e2213768fb714d6428c03e30fbb8d6411516e8',
    NOW(),
    DATE_ADD(NOW(), INTERVAL 30 DAY),
    'trialing'
) ON DUPLICATE KEY UPDATE status = VALUES(status);

-- 4. Insert Customer Database Connection (Replace host/user/password below)
INSERT INTO database_connections (
    id,
    org_id,
    dialect,
    host,
    port,
    database_name,
    username,
    password_cipher,
    read_only_verified,
    ssl_enabled,
    last_tested_at
) VALUES (
    'conn_olist_001',
    'org_olist_001',
    'mysql',                 -- Change to 'postgresql' if using Postgres
    'localhost',             -- Your DB Host
    3306,                    -- Your DB Port (3306 for MySQL, 5432 for Postgres)
    'olist',                 -- Your Olist DB Name
    'datachat_readonly',     -- <<< REPLACE WITH YOUR READ-ONLY USERNAME
    'your_readonly_password', -- <<< REPLACE WITH YOUR READ-ONLY PASSWORD
    TRUE,
    FALSE,
    NOW()
) ON DUPLICATE KEY UPDATE 
    username = VALUES(username),
    password_cipher = VALUES(password_cipher),
    host = VALUES(host),
    port = VALUES(port);
