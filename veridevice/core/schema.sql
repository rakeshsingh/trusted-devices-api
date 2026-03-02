CREATE TABLE IF NOT EXISTS Organization (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    data_residency TEXT NOT NULL,
    settings TEXT, -- JSON
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS Device (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL,
    device_name TEXT NOT NULL,
    serial_number_hash TEXT NOT NULL,
    fingerprint TEXT NOT NULL UNIQUE,
    fingerprint_collision_count INTEGER DEFAULT 0,
    platform TEXT NOT NULL,
    platform_version TEXT NOT NULL,
    trust_status TEXT NOT NULL DEFAULT 'PENDING',
    last_seen_at TIMESTAMP,
    last_policy_evaluation TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES Organization(id)
);

CREATE TABLE IF NOT EXISTS DeviceOwner (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    user_email TEXT NOT NULL,
    is_primary BOOLEAN DEFAULT 0,
    assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    revoked_at TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES Device(id)
);

CREATE TABLE IF NOT EXISTS DeviceCredential (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    credential_id TEXT NOT NULL UNIQUE,
    public_key TEXT NOT NULL,
    attestation_format TEXT NOT NULL,
    counter INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES Device(id)
);

CREATE TABLE IF NOT EXISTS DeviceTelemetryHistory (
    id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    os_family TEXT NOT NULL,
    os_version TEXT NOT NULL,
    disk_encrypted BOOLEAN NOT NULL,
    firewall_enabled BOOLEAN NOT NULL,
    security_agents TEXT, -- JSON
    reported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ttl TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES Device(id)
);

CREATE TABLE IF NOT EXISTS Policy (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL,
    name TEXT NOT NULL,
    rules TEXT NOT NULL, -- JSON
    priority INTEGER NOT NULL,
    enabled BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES Organization(id)
);

CREATE TABLE IF NOT EXISTS AuditLog (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    action_type TEXT NOT NULL,
    target_device_id TEXT,
    target_resource TEXT NOT NULL,
    result TEXT NOT NULL,
    source_ip TEXT NOT NULL,
    user_agent TEXT,
    metadata TEXT, -- JSON
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ttl TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES Organization(id),
    FOREIGN KEY (target_device_id) REFERENCES Device(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS ApiKey (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    key_prefix TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    scopes TEXT NOT NULL, -- JSON
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP,
    last_used_at TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES Organization(id)
);

CREATE TABLE IF NOT EXISTS Webhook (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL,
    url TEXT NOT NULL,
    events TEXT NOT NULL, -- JSON
    secret TEXT NOT NULL,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organization_id) REFERENCES Organization(id)
);
