# PsychHub Backend Engineering Specification — Deliverable 5: Authentication & Session Lifecycle Diagram

**Document Version:** 1.0.0  
**Status:** Implementation-Ready Engineering Architecture  
**Workstream:** BE-WS02 (Identity, Authentication & Authorization)  
**Agent Ownership:** Agent B01 (Registration, Authentication & Sessions) & Agent B02 (Roles, Permissions & Authorization)  
**Target File Path:** `docs/specifications/wave1/group_b/05_Authentication_and_Session_Lifecycle_Diagram.md`  
**Governing Documents:**  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_b\PROJECT.md`  
- `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_b_identity\analysis.md`  
- Group A Shared Contract Catalogue (`contracts.auth.principal.v1`, `contracts.database.session.v1`, `SecurityConfig`)  
- Group F Notification Catalogue (`07_Notification_Catalogue_and_Event_Mapping.md`)  
- Group F Audit Architecture (`08_Audit_Event_Architecture.md`)  

---

## 1. Executive Overview

This document specifies the end-to-end lifecycle, protocol interactions, security gates, cryptographic operations, and state machine transitions governing authentication and session management in PsychHub. 

All authentication flows adhere to the following core invariants:
1. **Zero-Trust Credential Validation:** Cleartext passwords are validated exclusively via constant-time comparison against Argon2id hashes ($m=65536\text{ KiB}, t=3, p=4$).
2. **Server-Managed Stateful Sessions:** Clients maintain session state via the `psychhub_session` cookie (`HttpOnly=True`, `Secure=True`, `SameSite=Lax`). The database stores only the hex-encoded SHA-256 digest of the raw session token.
3. **Dual Expiration Mechanics:** Every session is subject to an **Idle Inactivity Timeout** of 24 hours ($86,400\text{ s}$) and an **Absolute Maximum Lifetime Ceiling** of 7 days ($604,800\text{ s}$).
4. **Automated Abuse Defense:** Endpoint protection leverages a Redis-backed sliding-window rate limiter (10 req/min, fail-closed) and an exponential account lockout mechanism (5 failed attempts trigger a 15-minute freeze).
5. **Session Hijack Anomaly Revocation:** Client requests presenting active session tokens from distinct IP subnets or conflicting User-Agent headers are terminated immediately.

---

## 2. Diagram 1: Registration & Email Verification Sequence

This sequence specifies the workflow from client registration to active account activation, highlighting the single identity anchor, default `pending_verification` status, SHA-256 token hashing, and Group F notification dispatch.

```mermaid
sequenceDiagram
    autonumber
    actor User as Client Browser
    participant Gateway as Perimeter Gateway / RateLimiter
    participant Router as Auth Router (/api/v1/auth)
    participant Service as UserRegistrationService
    participant Hasher as Argon2id Cryptographic Engine
    participant DB as PostgreSQL (Identity Domain)
    participant EventBus as Redis Event Bus (Group F)

    User->>Gateway: POST /api/v1/auth/register\n{email, password, first_name, last_name, date_of_birth}
    Gateway->>Gateway: Check Sliding Window Rate Limit\nTier: auth_sensitive (10 req/min)
    
    alt Rate Limit Exceeded
        Gateway-->>User: HTTP 429 Too Many Requests (Retry-After: 45)
    else Rate Limit Permitted
        Gateway->>Router: Forward Registration Payload
    end

    Router->>Service: handle_registration(payload)
    
    Service->>Service: Validate Date of Birth\nEnsure age >= 13 years
    alt Age < 13 Years
        Service-->>User: HTTP 422 Unprocessable Entity\n{"code": "INELIGIBLE_AGE", "detail": "Under-13 registration prohibited"}
    end

    Service->>DB: Query User WHERE lower(email) = lower(:email)
    alt Email Already Registered
        DB-->>Service: Existing User Record Found
        Service-->>User: HTTP 409 Conflict\n{"code": "EMAIL_ALREADY_EXISTS", "detail": "Email registered"}
    end

    Service->>Hasher: Hash Password with Argon2id\n(m=65536 KiB, t=3, p=4, salt=16B CSPRNG)
    Hasher-->>Service: $argon2id$v=19$m=65536,t=3,p=4$...

    Service->>Service: Generate Email Verification Token\nraw_token = secrets.token_urlsafe(32)\ntoken_hash = sha256(raw_token).hexdigest()

    Service->>DB: BEGIN TRANSACTION
    Service->>DB: INSERT INTO users (\n  id, email, password_hash, account_status='pending_verification',\n  email_verified=false\n)
    Service->>DB: INSERT INTO user_profiles (\n  user_id, first_name, last_name, date_of_birth, timezone='Africa/Nairobi'\n)
    Service->>DB: INSERT INTO email_verifications (\n  user_id, email, token_hash, expires_at=NOW() + 24h, is_used=false\n)
    Service->>DB: INSERT INTO security_events (event_type='account_registered', ip, user_agent)
    Service->>DB: COMMIT TRANSACTION

    Service->>EventBus: Publish Notification Event\nevent_type='auth_email_verification'\npayload={email, raw_token, expires_at}
    EventBus-->>User: (Out-of-band: Email with verification link)

    Service-->>User: HTTP 201 Created\n{"id": "usr_...", "status": "pending_verification", "message": "Verification email dispatched"}

    %% Verification Flow %%
    Note over User,EventBus: --- Email Verification Step (Within 24 Hours) ---
    User->>Router: POST /api/v1/auth/verify-email/confirm\n{raw_token: "xyz..."}
    Router->>Service: confirm_email_verification(raw_token)
    Service->>Service: computed_hash = sha256(raw_token).hexdigest()
    
    Service->>DB: BEGIN TRANSACTION
    Service->>DB: SELECT * FROM email_verifications\nWHERE token_hash = :computed_hash FOR UPDATE
    
    alt Token Missing or Already Used
        Service-->>User: HTTP 400 Bad Request\n{"code": "INVALID_TOKEN", "detail": "Token invalid or already consumed"}
    else Token Expired (expires_at < NOW())
        Service-->>User: HTTP 410 Gone\n{"code": "TOKEN_EXPIRED", "detail": "Verification link expired. Request fresh link"}
    else Valid Unused Token
        Service->>DB: UPDATE email_verifications SET is_used=true, used_at=NOW()
        Service->>DB: UPDATE users SET account_status='active', email_verified=true
        Service->>DB: INSERT INTO account_status_history (\n  user_id, old_status='pending_verification', new_status='active',\n  reason='Email verification successful'\n)
        Service->>DB: INSERT INTO user_roles (user_id, role_id=(SELECT id FROM roles WHERE name='client'))
        Service->>DB: INSERT INTO security_events (event_type='email_verified')
        Service->>DB: COMMIT TRANSACTION
        Service-->>User: HTTP 200 OK\n{"status": "active", "email_verified": true, "role": "client"}
    end
```

---

## 3. Diagram 2: Login, Argon2id Validation & Session Issuance Sequence

This sequence illustrates credential authentication, rate limiting, anti-timing attack defense, session generation, and secure cookie issuance.

```mermaid
sequenceDiagram
    autonumber
    actor User as Client Browser
    participant Gateway as Perimeter Gateway / RateLimiter
    participant Router as Auth Router (/api/v1/auth/login)
    participant AuthService as AuthenticationService
    participant Hasher as Argon2id Engine (Constant-Time)
    participant DB as PostgreSQL (Identity Domain)
    participant Audit as Group F Audit Logger

    User->>Gateway: POST /api/v1/auth/login\n{email: "jane@example.com", password: "SecretPassword123!"}
    Gateway->>Gateway: Evaluate Redis Sliding Window Rate Limit\nKey: auth:login:ip:sha256(email)\nLimit: 10 req / 60 sec (Fail-Closed)
    
    alt Rate Limit Exceeded
        Gateway-->>User: HTTP 429 Too Many Requests (Retry-After: 60)
    else Permitted
        Gateway->>Router: Forward Login Request
    end

    Router->>AuthService: authenticate_user(email, password, ip, user_agent)
    AuthService->>DB: SELECT * FROM users WHERE lower(email) = lower(:email)

    alt User Not Found
        Note over AuthService,Hasher: Anti-Timing Defense: Compute dummy Argon2id hash<br/>to prevent timing-based user enumeration attacks
        AuthService->>Hasher: verify_password(password, DUMMY_ARGON2_HASH)
        AuthService->>DB: INSERT INTO security_events (event_type='login_failed_nonexistent_user', ip)
        AuthService-->>User: HTTP 401 Unauthorized\n{"code": "INVALID_CREDENTIALS", "detail": "Invalid email or password"}
    else User Locked (locked_until > NOW())
        AuthService-->>User: HTTP 423 Locked\n{"code": "ACCOUNT_LOCKED", "detail": "Account locked due to excessive failed attempts", "locked_until": "..."}
    else User Pending or Suspended
        AuthService-->>User: HTTP 403 Forbidden\n{"code": "ACCOUNT_INACTIVE", "status": user.account_status}
    else User Active & Not Locked
        AuthService->>Hasher: verify_password(password, user.password_hash)
        
        alt Password Mismatch
            AuthService->>DB: BEGIN TRANSACTION
            AuthService->>DB: UPDATE users SET failed_login_attempts = failed_login_attempts + 1
            
            alt New failed_login_attempts >= 5
                AuthService->>DB: UPDATE users SET locked_until = NOW() + INTERVAL '15 minutes'
                AuthService->>DB: INSERT INTO security_events (event_type='account_lockout_applied', ip)
                AuthService->>Audit: Publish Audit Event: auth.lockout.applied
                AuthService->>DB: COMMIT TRANSACTION
                AuthService-->>User: HTTP 423 Locked\n{"code": "ACCOUNT_LOCKED", "detail": "Account locked for 15 minutes"}
            else Failed Attempts < 5
                AuthService->>DB: INSERT INTO security_events (event_type='login_failed', ip)
                AuthService->>DB: COMMIT TRANSACTION
                AuthService-->>User: HTTP 401 Unauthorized\n{"code": "INVALID_CREDENTIALS", "attempts_remaining": 5 - attempts}
            end

        else Password Matches (Authentication Successful)
            AuthService->>DB: BEGIN TRANSACTION
            AuthService->>DB: UPDATE users SET failed_login_attempts = 0, locked_until = NULL
            
            Note over AuthService: Generate Cryptographic Session Token:<br/>raw_token = secrets.token_urlsafe(32)<br/>token_hash = sha256(raw_token).hexdigest()
            
            AuthService->>DB: INSERT INTO auth_sessions (\n  user_id=user.id, session_token_hash=:token_hash,\n  ip_address=:ip, user_agent=:user_agent,\n  expires_at=NOW() + INTERVAL '24 hours',\n  is_revoked=false\n) RETURNING id
            AuthService->>DB: INSERT INTO security_events (event_type='login_success', user_id=user.id, ip=:ip)
            AuthService->>Audit: Publish Audit Event: auth.session.created
            AuthService->>DB: COMMIT TRANSACTION

            Router-->>User: HTTP 200 OK\nSet-Cookie: psychhub_session=raw_token; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=604800\n{"user_id": "usr_...", "roles": ["client"], "display_name": "Jane"}
        end
    end
```

---

## 4. Diagram 3: Dual-Expiry Session Lifecycle State Machine

This state diagram depicts the dual-expiry engine enforcing both a **24-hour idle sliding timeout** and a **7-day absolute lifetime ceiling**, alongside administrative, security, and explicit revocation transitions.

```mermaid
stateDiagram-v2
    [*] --> SessionCreated: POST /auth/login\n(Argon2id match)

    state SessionCreated {
        [*] --> ActiveValid: Token hashed & persisted in auth_sessions\nSet-Cookie: psychhub_session
    }

    state ActiveValid {
        note right of ActiveValid
          Dual Invariants:
          1. Idle Timeout: last_activity + 24h > NOW()
          2. Absolute Ceiling: created_at + 7d > NOW()
          3. is_revoked == False
        end note

        ActiveValid --> ActiveValid: HTTP Request within 24h\n(Sliding idle expiration extended: expires_at = NOW() + 24h)
    }

    ActiveValid --> ExpiredIdle: Inactivity > 24 Hours\n(last_activity + 24h <= NOW())
    ActiveValid --> ExpiredAbsolute: Age >= 7 Days\n(created_at + 7d <= NOW() reached)
    ActiveValid --> RevokedExplicit: POST /auth/logout\n(Explicit user termination)
    ActiveValid --> RevokedSecurity: Anomaly Detected\n(Subnet shift or User-Agent divergence)
    ActiveValid --> RevokedBulk: Password Reset Completed\n(Global session purge across all devices)
    ActiveValid --> RevokedAdministrative: Account Suspended / Deactivated\n(Status transition in account_status_history)

    state ExpiredIdle {
        [*] --> IdleTermination: Database sweeper or next request\nmarks expired, returns HTTP 401
    }

    state ExpiredAbsolute {
        [*] --> AbsoluteTermination: Hard lifetime limit reached\nForced re-authentication, returns HTTP 401
    }

    state RevokedExplicit {
        [*] --> LogoutDone: is_revoked=true, revoked_at=NOW(), reason='user_logout'\nCookie cleared (Max-Age=0)
    }

    state RevokedSecurity {
        [*] --> HijackLogged: is_revoked=true, reason='session_hijack_detected'\nSecurity telemetry recorded
    }

    state RevokedBulk {
        [*] --> BulkPurged: is_revoked=true, reason='password_reset'\nAll sessions for user_id invalidated
    }

    state RevokedAdministrative {
        [*] --> AdminLocked: is_revoked=true, reason='account_suspended'\nUser blocked from all endpoints
    }

    ExpiredIdle --> [*]
    ExpiredAbsolute --> [*]
    RevokedExplicit --> [*]
    RevokedSecurity --> [*]
    RevokedBulk --> [*]
    RevokedAdministrative --> [*]
```

---

## 5. Diagram 4: Password Recovery, Reset & Global Session Revocation

This sequence diagram details the zero-knowledge initiation, rate-limited delivery, single-use token consumption, atomic password update, and global session revocation across all active devices.

```mermaid
sequenceDiagram
    autonumber
    actor User as Client Browser
    participant Gateway as RateLimiter / Gateway
    participant Router as Auth Router (/password-reset)
    participant Service as PasswordRecoveryService
    participant Hasher as Argon2id Engine
    participant DB as PostgreSQL (Identity Domain)
    participant Redis as Redis Cache (Ephemeral Tokens)
    participant EventBus as Group F Notifications (Event 01)

    %% Request Reset %%
    User->>Gateway: POST /api/v1/auth/password-reset/request\n{email: "user@example.com"}
    Gateway->>Gateway: Check Rate Limit\nTier: auth_sensitive (5 req / 15 min per IP+Email)
    Gateway->>Router: Forward Request
    Router->>Service: initiate_password_reset(email)

    Service->>DB: SELECT id, email, account_status FROM users WHERE lower(email) = lower(:email)

    alt Email Not Found or Account Deactivated
        Note over Service: Return identical HTTP 202 Accepted<br/>to strictly prevent account enumeration
        Service-->>User: HTTP 202 Accepted\n{"message": "If the account exists, a reset link has been dispatched"}
    else Valid User Account
        Service->>Service: Generate 32-Byte Reset Token\nraw_token = secrets.token_urlsafe(32)\ntoken_hash = sha256(raw_token).hexdigest()
        
        Note over Service,Redis: Store token in Redis with deterministic 15-minute TTL:<br/>KEY: auth:pwd_reset:{token_hash} -> VALUE: user_id (TTL: 900s)
        Service->>Redis: SETEX auth:pwd_reset:token_hash 900 user_id
        
        Service->>EventBus: Publish Notification Event (CRITICAL)\nevent_type='auth_password_reset'\npayload={email, raw_token, expires_in_minutes: 15}
        EventBus-->>User: (Out-of-band: Email with 15-minute secure reset link)

        Service-->>User: HTTP 202 Accepted\n{"message": "If the account exists, a reset link has been dispatched"}
    end

    %% Confirm Reset %%
    Note over User,EventBus: --- Password Reset Execution Step ---
    User->>Router: POST /api/v1/auth/password-reset/confirm\n{raw_token: "xyz...", new_password: "NewStrongPassword456!"}
    Router->>Service: execute_password_reset(raw_token, new_password)
    Service->>Service: token_hash = sha256(raw_token).hexdigest()

    Service->>Redis: GET auth:pwd_reset:token_hash
    alt Token Missing or Expired in Redis
        Redis-->>Service: NULL
        Service-->>User: HTTP 400 Bad Request\n{"code": "INVALID_RESET_TOKEN", "detail": "Reset link expired or invalid"}
    else Token Found (user_id resolved)
        Redis-->>Service: user_id = "usr_01..."
        Service->>Redis: DEL auth:pwd_reset:token_hash (Single-Use Invalidation)

        Service->>Hasher: Hash New Password with Argon2id\n(m=65536 KiB, t=3, p=4, salt=16B CSPRNG)
        Hasher-->>Service: $argon2id$v=19$m=65536,t=3,p=4$...

        Service->>DB: BEGIN TRANSACTION
        Service->>DB: UPDATE users SET password_hash = :new_hash, updated_at = NOW()\nWHERE id = :user_id
        
        Note over Service,DB: Global Session Revocation Invariant:<br/>Immediately invalidate ALL active sessions across all devices
        Service->>DB: UPDATE auth_sessions\nSET is_revoked = true, revoked_at = NOW(),\n    revocation_reason = 'password_reset'\nWHERE user_id = :user_id AND is_revoked = false
        
        Service->>DB: INSERT INTO security_events (\n  user_id=:user_id, event_type='password_reset_completed',\n  details='All active sessions terminated'\n)
        Service->>DB: COMMIT TRANSACTION

        Service-->>User: HTTP 200 OK\n{"status": "success", "message": "Password updated successfully. All active sessions have been terminated. Please log in with your new password."}
    end
```

---

## 6. Diagram 5: Brute-Force Lockout & Security Event Telemetry

This diagram specifies the progressive mitigation pipeline responding to consecutive failed authentication attempts, reaching the 5-attempt ceiling, enforcing a 15-minute lockout, and logging operational security events.

```mermaid
sequenceDiagram
    autonumber
    actor Attacker as Probing Client / Attacker
    participant Router as Auth Router (/api/v1/auth/login)
    participant AuthService as AuthenticationService
    participant DB as PostgreSQL (Identity Domain)
    participant SecurityEvents as security_events Table
    participant AuditLog as audit_events Table (Hash-Chained)

    loop Attempts 1 through 4 (Invalid Passwords)
        Attacker->>Router: POST /api/v1/auth/login {email, wrong_password}
        Router->>AuthService: authenticate_user(...)
        AuthService->>DB: UPDATE users SET failed_login_attempts = failed_login_attempts + 1
        AuthService->>SecurityEvents: INSERT INTO security_events (\n  event_type='login_failed', ip, user_agent, details='attempt_count=N'\n)
        AuthService-->>Attacker: HTTP 401 Unauthorized\n{"code": "INVALID_CREDENTIALS", "detail": "Invalid credentials"}
    end

    %% Attempt 5: Lockout Triggered %%
    Note over Attacker,AuditLog: --- 5th Consecutive Failed Attempt Triggers Lockout ---
    Attacker->>Router: POST /api/v1/auth/login {email, wrong_password}
    Router->>AuthService: authenticate_user(...)
    AuthService->>DB: BEGIN TRANSACTION
    AuthService->>DB: UPDATE users\nSET failed_login_attempts = 5,\n    locked_until = NOW() + INTERVAL '15 minutes'\nWHERE lower(email) = lower(:email)
    
    AuthService->>SecurityEvents: INSERT INTO security_events (\n  event_type='account_lockout_applied', ip, user_agent,\n  details='duration=15m, failed_count=5'\n)
    AuthService->>AuditLog: INSERT INTO audit_events (\n  event_type='auth.lockout.applied', actor_role='system',\n  action='ACCOUNT_LOCKOUT', resource_type='user', resource_id=user.id\n)
    AuthService->>DB: COMMIT TRANSACTION

    AuthService-->>Attacker: HTTP 423 Locked\n{"code": "ACCOUNT_LOCKED", "detail": "Account locked for 15 minutes due to excessive failed attempts", "locked_until": "2026-11-10T16:45:00Z"}

    %% Attempt 6: Rejected Before Password Evaluation %%
    Note over Attacker,AuthService: --- Attempt 6 Arrives During Lockout Window ---
    Attacker->>Router: POST /api/v1/auth/login {email, any_password}
    Router->>AuthService: authenticate_user(...)
    AuthService->>DB: SELECT locked_until FROM users WHERE lower(email) = lower(:email)
    DB-->>AuthService: locked_until = 2026-11-10T16:45:00Z (NOW() < locked_until)
    
    Note over AuthService: Rejection occurs immediately without executing Argon2id<br/>preserving backend CPU and preventing verification
    AuthService->>SecurityEvents: INSERT INTO security_events (\n  event_type='login_attempt_during_lockout', ip\n)
    AuthService-->>Attacker: HTTP 423 Locked\n{"code": "ACCOUNT_LOCKED", "detail": "Account is locked. Try again after 2026-11-10T16:45:00Z"}
```

---

## 7. Edge Case Sequence: Session Hijack Detection & Anomaly Invalidation

This diagram specifies the real-time anomaly detection mechanism triggered when a valid session token is presented alongside an anomalous IP subnet or diverging browser User-Agent header.

```mermaid
sequenceDiagram
    autonumber
    actor Attacker as Malicious Actor (Exfiltrated Cookie)
    participant Gateway as Perimeter Gateway
    participant Dep as get_current_principal Dependency
    participant DB as PostgreSQL (Identity Domain)
    participant Telemetry as security_events Table

    Attacker->>Gateway: GET /api/v1/client/profile\nCookie: psychhub_session=valid_stolen_token\nUser-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64)\nIP: 197.232.10.88 (Subnet shift from original 105.160.40.12)

    Gateway->>Dep: Resolve Principal from Session Cookie
    Dep->>Dep: Hash inbound token: sha256(valid_stolen_token).hexdigest()
    Dep->>DB: SELECT * FROM auth_sessions WHERE session_token_hash = :hash

    DB-->>Dep: Session Record Found:\nuser_id = usr_01, ip_address = 105.160.40.12,\nuser_agent = 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0...)',\nis_revoked = false, expires_at = NOW() + 18h

    Note over Dep: Anomaly Inspection Engine:\n1. User-Agent Mismatch: iPhone Mobile vs Windows Desktop\n2. IP Subnet Divergence: Significant geographical leap detected
    
    Dep->>DB: BEGIN TRANSACTION
    Dep->>DB: UPDATE auth_sessions\nSET is_revoked = true, revoked_at = NOW(),\n    revocation_reason = 'session_hijack_detected'\nWHERE id = :session_id
    
    Dep->>Telemetry: INSERT INTO security_events (\n  user_id = usr_01, event_type = 'session_hijack_detected',\n  ip_address = '197.232.10.88',\n  user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',\n  details = 'Expected IP=105.160.40.12, Expected UA=iPhone Mobile'\n)
    Dep->>DB: COMMIT TRANSACTION

    Dep-->>Attacker: HTTP 401 Unauthorized\nSet-Cookie: psychhub_session=; Path=/; Max-Age=0\n{"code": "SESSION_REVOKED", "detail": "Session terminated due to security policy"}
```

---

## 8. Cryptographic & Operational Summary Table

| Parameter | Specification Standard | Enforcement Location | Failure Result |
|-----------|------------------------|----------------------|----------------|
| **Password Hashing** | Argon2id ($m=65536\text{ KiB}, t=3, p=4$, salt $16\text{B}$) | `AuthService.hash_password` | HTTP 500 if crypto fails |
| **Password Comparison** | Constant-Time String Equality | `secrets.compare_digest` | Prevents side-channel timing leaks |
| **Session Cookie** | `HttpOnly=True`, `Secure=True`, `SameSite=Lax` | FastAPI `Response.set_cookie` | Blocks XSS cookie theft |
| **Session Token Entropy** | 256 bits ($32\text{ bytes}$ URL-Safe Base64) | `secrets.token_urlsafe(32)` | Unpredictable CSPRNG generation |
| **Session DB Storage** | SHA-256 Hex Digest ($64\text{ chars}$) | `hashlib.sha256(raw).hexdigest()` | Database breach does not leak raw cookies |
| **Session Idle Timeout** | 24 Hours ($86,400\text{ seconds}$) | `auth_sessions.expires_at` | HTTP 401 Unauthorized + Cookie Cleared |
| **Session Absolute Ceiling** | 7 Days ($604,800\text{ seconds}$) | `auth_sessions.created_at + 7d` | HTTP 401 Unauthorized + Re-login required |
| **Verification Token TTL** | 24 Hours ($86,400\text{ seconds}$) | `email_verifications.expires_at` | HTTP 410 Gone |
| **Password Reset TTL** | 15 Minutes ($900\text{ seconds}$) | Redis `EXPIRE` key | HTTP 400 Bad Request |
| **Rate Limiting** | 10 req / 60 sec sliding window | Redis Lua Atomic Script | HTTP 429 Too Many Requests |
| **Lockout Ceiling** | 5 consecutive failed attempts | `users.failed_login_attempts` | HTTP 423 Locked for 15 minutes |
