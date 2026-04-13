-- Seed file for test-veridevice D1 database

-- 1. Organization
INSERT INTO Organization (id, name, data_residency, settings) 
VALUES ('org_acme_123', 'Acme Corp', 'US', '{"allow_byod": true}');

-- 2. API Key (Secret: vd_sk_sample_secret_key_for_testing_only)
-- Hash of 'vd_sk_sample_secret_key_for_testing_only'
INSERT INTO ApiKey (id, organization_id, key_hash, key_prefix, name, scopes, status) 
VALUES ('key_123', 'org_acme_123', '7f83b1657ff1fc53b92dc18148a1d65dfc2d4b1fa3d677284addd200126d9069', 'vd_pk_test_123', 'Default API Key', '["admin", "read", "write"]', 'ACTIVE');

-- 3. Policy
INSERT INTO Policy (id, organization_id, name, rules, priority, enabled) 
VALUES ('pol_123', 'org_acme_123', 'Default Security Policy', '{"min_os_version": "12.0", "require_encryption": true}', 0, 1);

-- 4. Device
INSERT INTO Device (id, organization_id, device_name, serial_number_hash, fingerprint, platform, platform_version, trust_status) 
VALUES ('dev_laptop_123', 'org_acme_123', 'Work Laptop', 'hash_serial_abc123', 'fingerprint_xyz_789', 'macos', '14.2.1', 'TRUSTED');

-- 5. Device Owner
INSERT INTO DeviceOwner (id, device_id, user_email, is_primary) 
VALUES ('own_123', 'dev_laptop_123', 'admin@acme.com', 1);

-- 6. Device Credential
INSERT INTO DeviceCredential (id, device_id, credential_id, public_key, attestation_format, status) 
VALUES ('cred_123', 'dev_laptop_123', 'cred_id_001', 'dummy_public_key_pem_format', 'none', 'ACTIVE');

-- 7. Device Telemetry
INSERT INTO DeviceTelemetryHistory (id, device_id, os_family, os_version, disk_encrypted, firewall_enabled, security_agents) 
VALUES ('tel_123', 'dev_laptop_123', 'macos', '14.2.1', 1, 1, '["crowdstrike", "jamf"]');

-- 8. Audit Log
INSERT INTO AuditLog (id, organization_id, actor_id, actor_type, action_type, target_device_id, target_resource, result, source_ip)
VALUES ('log_123', 'org_acme_123', 'admin@acme.com', 'USER', 'DEVICE_VERIFY', 'dev_laptop_123', 'Device', 'SUCCESS', '127.0.0.1');
