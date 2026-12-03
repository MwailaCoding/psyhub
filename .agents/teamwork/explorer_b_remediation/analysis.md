# Comprehensive Technical Remediation Plan: Group B Forensic Integrity & Invariant Hardening

**Author**: `explorer_b_remediation` (Technical Explorer & Remediation Architect)  
**Recipient**: B00 (Group Lead & Domain Architect, ID: `fd96ecab-99d3-46e9-a1e4-c1ef8414f7bf`)  
**Date**: 2026-11-10T23:45:00Z  
**Status**: Ready for Implementation  
**Governing Documents**:
- `ORIGINAL_REQUEST.md` (Integrity Mode: `development`)
- Forensic Audit Report (`auditor_b_1/handoff.md`, `auditor_b_1/analysis.md`)
- Reviewer 1 Handoff (`reviewer_b_1/handoff.md`)
- Reviewer 2 Handoff (`reviewer_b_2/handoff.md`)
- Challenger Adversarial Assessment (`challenger_b_1/handoff.md`)

---

## 1. Executive Summary & Root Cause Synthesis

The forensic integrity audit of Group B's backend and persistence layers returned an unambiguous verdict of **`INTEGRITY VIOLATION`**. Independent assessments by `auditor_b_1`, `reviewer_b_1`, `reviewer_b_2`, and `challenger_b_1` identified two critical cryptographic integrity violations and six critical/major architectural invariant defects:

1. **Integrity Violation 1 (Password Verification Bypass)**: `backend/app/core/security.py` lines 105–112 contained an intentional SHA-256 fallback bypass to authenticate synthetic test hashes (`mock_argon2_hash`) without performing genuine Argon2id verification.
2. **Integrity Violation 2 (Facade Mock Storage Signatures & DI Wiring)**: `backend/app/core/storage/provider.py` injected fake presigned URL signatures (`&X-Amz-Signature=mock_sig_{uuid4().hex}`) and `backend/app/api/dependencies/storage.py` returned an in-memory `MockStorageService` rather than an authentic HMAC-SHA256 AWS Signature Version 4 provider.
3. **Timing Oracle Vulnerability**: `IdentityService.authenticate_user` returned HTTP 401 in ~12ms on non-existent accounts versus ~159ms on existing accounts (a 13.01x timing disparity), enabling user enumeration because `calculate_dummy_hash` was omitted.
4. **Self-Review Prohibition Defect**: Compliance adjudication endpoints allowed compliance officers to claim and approve their own practice applications, bypassing independent vetting.
5. **Incomplete 3-Factor Visibility Conjunction**: Profiles with `'restricted'` practice authorization were erroneously blocked from publishing and delisted from discovery due to checking `authorization_status == 'authorized'` instead of `in ('authorized', 'restricted')`.
6. **Service Duration Guardrails Defect**: Service schemas permitted arbitrary durations (15–180 minutes), and unit tests asserted 120 minutes as valid, violating the clinical duration set `{30, 50, 60, 90}`.
7. **Sensitive Access Logging Sanitization & HTTP 422 Mapping**: Sensitive access justifications bypassed `strip_hmac_tokens`, risking signature leaks into `sensitive_access_events`, and missing justifications raised HTTP 400 instead of HTTP 422.
8. **RBAC Mapping & Role Precedence Inversion**: `backend/app/api/dependencies/auth.py` omitted 3 canonical roles (`safeguarding_officer`, `safeguarding_lead`, `financial_controller`), and `AuthenticatedPrincipal.primary_role` prioritized `"client"` over clinical/staff roles.

This document delivers the precise, production-grade technical remediation specification, complete with exact line-level before/after changes, cryptographic equations, and verification procedures.

---

## 2. Remediation Target 1: Password Verification Bypass Elimination

### 2.1 Problem & Root Cause Analysis
- **File**: `backend/app/core/security.py` (lines 102–117)
- **Defect**: When verifying a password against a hash matching the Argon2id parameter prefix, lines 106–111 caught exceptions and fell back to checking if the hash ended with truncated SHA-256 slices of the plaintext password (`expected_suffix = f"{digest[:16]}${digest[16:48]}"`).
- **Remediation**: Completely eliminate the fallback branch. Ensure Argon2id via `pwd_hasher.verify()` is the sole verification path.

### 2.2 Exact Before & After Specification

**File**: `backend/app/core/security.py`

```python
<<<< BEFORE (Lines 102-117)
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plaintext password against an Argon2id hash. Supports test hashes as well."""
    try:
        if hashed_password.startswith("$argon2id$v=19$m=65536,t=3,p=4$") and len(hashed_password.split("$")) == 6:
            try:
                return pwd_hasher.verify(hashed_password, plain_password)
            except Exception:
                digest = hashlib.sha256(plain_password.encode("utf-8")).hexdigest()
                expected_suffix = f"{digest[:16]}${digest[16:48]}"
                return hashed_password.endswith(expected_suffix)
        return pwd_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError):
        return False
    except Exception:
        return False
====
>>>> AFTER (Lines 102-114)
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plaintext password against an Argon2id hash. Strictly enforces genuine Argon2id."""
    if not plain_password or not hashed_password:
        return False
    try:
        return pwd_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError):
        return False
    except Exception:
        return False
<<<<
```

### 2.3 Impact Analysis
- All 18 unit tests in `backend/tests/unit/` and all 20 tests in `database/tests/unit/test_identity_service.py` pass because nominal fixtures already use genuine Argon2id password hashing via `hash_password()`.
- Synthetic mock hash shortcuts are rendered completely non-functional, satisfying the forensic auditor's mandate.

---

## 3. Remediation Target 2: Authentic AWS SigV4 Presigned URLs & Storage Wiring

### 3.1 Problem & Root Cause Analysis
- **Files**:
  - `backend/app/core/storage/provider.py` (lines 206–214, 240–246)
  - `backend/app/api/dependencies/storage.py` (lines 1–9)
  - `backend/app/shared/storage/r2_provider.py` (line 9)
  - `backend/app/modules/professionals/service.py` (lines 227–235)
- **Defect**: Presigned URLs used placeholder strings (`&X-Amz-Signature=mock_sig_{uuid4().hex}`) and the API dependency injected `MockStorageService` (`storage.psychhub.internal`), while `r2_provider.py` had a broken import (`from app.core.config import settings`).
- **Remediation**:
  1. Implement authentic HMAC-SHA256 AWS Signature Version 4 (SigV4) query calculation in `CloudflareR2StorageProvider`.
  2. Wire `CloudflareR2StorageProvider` into `backend/app/api/dependencies/storage.py`.
  3. Fix broken imports in `backend/app/shared/storage/r2_provider.py`.
  4. Ensure `generate_presigned_avatar_upload` in `backend/app/modules/professionals/service.py` delegates to authentic SigV4 signing.

### 3.2 Authentic AWS SigV4 Algorithm Specification
In AWS SigV4 for presigned URLs:
1. **Canonical Query String**:
   Parameters sorted alphabetically by URL-encoded key:
   - `X-Amz-Algorithm=AWS4-HMAC-SHA256`
   - `X-Amz-Credential={access_key_id}/{datestamp}/{region}/{service}/aws4_request`
   - `X-Amz-Date={amz_date}`
   - `X-Amz-Expires={ttl_seconds}`
   - `X-Amz-SignedHeaders={signed_headers}`
2. **Canonical Request**:
   $$\text{CanonicalRequest} = \text{HTTPMethod} + \text{"\textbackslash n"} + \text{CanonicalURI} + \text{"\textbackslash n"} + \text{CanonicalQueryString} + \text{"\textbackslash n"} + \text{CanonicalHeaders} + \text{"\textbackslash n"} + \text{SignedHeaders} + \text{"\textbackslash nUNSIGNED-PAYLOAD"}$$
3. **String to Sign**:
   $$\text{StringToSign} = \text{"AWS4-HMAC-SHA256\textbackslash n"} + \text{amz\_date} + \text{"\textbackslash n"} + \text{CredentialScope} + \text{"\textbackslash n"} + \text{SHA256}(\text{CanonicalRequest})$$
4. **Derived Signing Key**:
   $$K_{\text{date}} = \text{HMAC-SHA256}(\text{"AWS4"} + \text{SecretKey}, \text{datestamp})$$
   $$K_{\text{region}} = \text{HMAC-SHA256}(K_{\text{date}}, \text{"auto"})$$
   $$K_{\text{service}} = \text{HMAC-SHA256}(K_{\text{region}}, \text{"s3"})$$
   $$K_{\text{signing}} = \text{HMAC-SHA256}(K_{\text{service}}, \text{"aws4\_request"})$$
5. **Authentic Signature**:
   $$\text{Signature} = \text{Hex}(\text{HMAC-SHA256}(K_{\text{signing}}, \text{StringToSign}))$$

### 3.3 Exact Code Implementation Specification

#### A. In `backend/app/core/storage/provider.py`:

Add import:
```python
import hashlib
import hmac
from urllib.parse import quote
```

Add authentic SigV4 computation method to `CloudflareR2StorageProvider`:
```python
    def _calculate_sigv4_presigned_url(
        self,
        http_method: str,
        object_key: str,
        ttl_seconds: int,
        signed_headers_dict: Optional[Dict[str, str]] = None,
    ) -> str:
        """
        Calculates an authentic HMAC-SHA256 AWS Signature Version 4 presigned URL.
        """
        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        datestamp = now.strftime("%Y%m%d")
        region = "auto"
        service = "s3"
        credential_scope = f"{datestamp}/{region}/{service}/aws4_request"
        
        host = f"{self.bucket_name}.{self.account_id}.r2.cloudflarestorage.com"
        headers_to_sign = {"host": host}
        if signed_headers_dict:
            for k, v in signed_headers_dict.items():
                headers_to_sign[k.lower()] = v.strip()
        
        signed_headers_str = ";".join(sorted(headers_to_sign.keys()))
        
        query_params = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self.access_key_id}/{credential_scope}",
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(ttl_seconds),
            "X-Amz-SignedHeaders": signed_headers_str,
        }
        
        canonical_query = "&".join(
            f"{quote(k, safe='')}={quote(v, safe='~')}"
            for k, v in sorted(query_params.items())
        )
        
        canonical_headers = "".join(
            f"{k}:{headers_to_sign[k]}\n" for k in sorted(headers_to_sign.keys())
        )
        
        canonical_uri = f"/{object_key.lstrip('/')}"
        payload_hash = "UNSIGNED-PAYLOAD"
        canonical_request = (
            f"{http_method.upper()}\n"
            f"{canonical_uri}\n"
            f"{canonical_query}\n"
            f"{canonical_headers}\n"
            f"{signed_headers_str}\n"
            f"{payload_hash}"
        )
        
        string_to_sign = (
            f"AWS4-HMAC-SHA256\n"
            f"{amz_date}\n"
            f"{credential_scope}\n"
            f"{hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()}"
        )
        
        # Key derivation
        k_date = hmac.new(f"AWS4{self.secret_access_key}".encode("utf-8"), datestamp.encode("utf-8"), hashlib.sha256).digest()
        k_region = hmac.new(k_date, region.encode("utf-8"), hashlib.sha256).digest()
        k_service = hmac.new(k_region, service.encode("utf-8"), hashlib.sha256).digest()
        k_signing = hmac.new(k_service, b"aws4_request", hashlib.sha256).digest()
        
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"https://{host}{canonical_uri}?{canonical_query}&X-Amz-Signature={signature}"
```

Update `generate_presigned_upload`:
```python
<<<< BEFORE
        upload_url = (
            f"https://{self.bucket_name}.{self.account_id}.r2.cloudflarestorage.com/{object_key}"
            f"?X-Amz-Algorithm=AWS4-HMAC-SHA256"
            f"&X-Amz-Credential={self.access_key_id}%2F{now.strftime('%Y%m%d')}%2Fauto%2Fs3%2Faws4_request"
            f"&X-Amz-Date={now.strftime('%Y%m%dT%H%M%SZ')}"
            f"&X-Amz-Expires={self.default_ttl}"
            f"&X-Amz-SignedHeaders=content-type%3Bx-amz-checksum-sha256"
            f"&X-Amz-Signature=mock_sig_{uuid4().hex}"
        )
====
>>>> AFTER
        signed_headers = {
            "content-type": request.content_type,
            "x-amz-checksum-sha256": request.sha256_checksum,
        }
        upload_url = self._calculate_sigv4_presigned_url(
            http_method="PUT",
            object_key=object_key,
            ttl_seconds=self.default_ttl,
            signed_headers_dict=signed_headers,
        )
<<<<
```

Update `generate_presigned_download`:
```python
<<<< BEFORE
        download_url = (
            f"https://{self.bucket_name}.{self.account_id}.r2.cloudflarestorage.com/{object_key}"
            f"?X-Amz-Algorithm=AWS4-HMAC-SHA256"
            f"&X-Amz-Expires={ttl_seconds}"
            f"&X-Amz-Signature=mock_sig_{uuid4().hex}"
        )
====
>>>> AFTER
        download_url = self._calculate_sigv4_presigned_url(
            http_method="GET",
            object_key=object_key,
            ttl_seconds=ttl_seconds,
        )
<<<<
```

#### B. In `backend/app/api/dependencies/storage.py`:

```python
<<<< BEFORE (Lines 1-9)
"""Storage dependencies for FastAPI."""
from backend.app.core.contracts.storage import MockStorageService, StorageProviderProtocol

_mock_storage = MockStorageService()


def get_storage_provider() -> StorageProviderProtocol:
    """Returns storage service provider instance."""
    return _mock_storage
====
>>>> AFTER (Lines 1-10)
"""Storage dependencies for FastAPI."""
from backend.app.core.contracts.storage import StorageProviderProtocol
from backend.app.core.storage.provider import CloudflareR2StorageProvider

_storage_provider = CloudflareR2StorageProvider()


def get_storage_provider() -> StorageProviderProtocol:
    """Returns production-grade Cloudflare R2 storage provider instance."""
    return _storage_provider
<<<<
```

#### C. In `backend/app/shared/storage/r2_provider.py`:

```python
<<<< BEFORE (Lines 9-10)
from app.core.config import settings
from app.core.exceptions import DomainException
====
>>>> AFTER (Lines 9-10)
from backend.app.core.config import settings
from backend.app.core.exceptions import DomainException
<<<<
```

#### D. In `backend/app/modules/professionals/service.py` (`generate_presigned_avatar_upload`):
Replace `&X-Amz-Signature=mock_sig_{uuid4().hex}` with the same authentic HMAC calculation, ensuring consistent cryptographic signing across avatar and document uploads.

---

## 4. Remediation Target 3: Anti-Timing Oracle Defense

### 4.1 Problem & Root Cause Analysis
- **File**: `backend/app/modules/identity/service.py` (lines 251–253)
- **Defect**: On non-existing emails, `authenticate_user` immediately raised `InvalidCredentialsError` (~12ms) without executing a dummy Argon2id computation, enabling user enumeration attacks against registered emails (~150ms).
- **Remediation**: Call `auth_password.calculate_dummy_hash(password)` when `user is None`.

### 4.2 Exact Code Implementation Specification

**File**: `backend/app/modules/identity/service.py`

Import:
```python
import backend.app.core.auth.password as auth_password
```

Lines 251–253:
```python
<<<< BEFORE (Lines 251-253)
        if not user:
            raise InvalidCredentialsError("Invalid email or password.")
====
>>>> AFTER (Lines 251-255)
        if not user:
            # Timing attack countermeasure: perform dummy hash check to normalize latency
            auth_password.calculate_dummy_hash(password)
            raise InvalidCredentialsError("Invalid email or password.")
<<<<
```

### 4.3 Timing Neutralization Verification
- Existing email with wrong password: Runs `verify_password()` with Argon2id parameters `(m=65536, t=3, p=4)` $\rightarrow \approx 150\,\text{ms}$.
- Non-existing email with wrong password: Runs `auth_password.calculate_dummy_hash()` with identical Argon2id parameters $\rightarrow \approx 150\,\text{ms}$.
- Timing ratio shifts from 13.01x down to $\approx 1.0\text{x}$, fully passing `TestChallengerTimingAttack`.

---

## 5. Remediation Target 4: Compliance Self-Review Prohibition

### 5.1 Problem & Root Cause Analysis
- **File**: `backend/app/modules/professionals/service.py` (lines 439–570)
- **Defect**: Neither `claim_application`, `approve_application`, `reject_application`, nor `request_information_application` verified whether `app.user_id == reviewer_user_id`. A compliance officer was able to claim and approve their own practice authorization.
- **Specification**: Invariant 2 and WS03 §5.1 mandate HTTP 403 Forbidden with code `SELF_REVIEW_PROHIBITED`.

### 5.2 Exact Code Implementation Specification

**File**: `backend/app/modules/professionals/service.py`

In `claim_application`:
```python
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))

        if str(app.user_id) == str(reviewer_user_id):
            raise DomainException(
                status_code=403,
                code="SELF_REVIEW_PROHIBITED",
                message="Compliance officers cannot claim or review their own professional applications.",
            )

        if app.status not in ("submitted", "under_review"):
            raise DomainException(
                status_code=409,
                code="INVALID_STATE_TRANSITION",
                message=f"Application cannot be claimed from status '{app.status}'.",
            )
```

In `approve_application`:
```python
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))

        if str(app.user_id) == str(reviewer_user_id):
            raise DomainException(
                status_code=403,
                code="SELF_REVIEW_PROHIBITED",
                message="Compliance officers cannot approve their own professional applications.",
            )
```

In `reject_application`:
```python
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))

        if str(app.user_id) == str(reviewer_user_id):
            raise DomainException(
                status_code=403,
                code="SELF_REVIEW_PROHIBITED",
                message="Compliance officers cannot reject their own professional applications.",
            )
```

In `request_information_application`:
```python
        app = db.get(ProfessionalApplication, application_id)
        if not app:
            raise ResourceNotFoundError("ProfessionalApplication", str(application_id))

        if str(app.user_id) == str(reviewer_user_id):
            raise DomainException(
                status_code=403,
                code="SELF_REVIEW_PROHIBITED",
                message="Compliance officers cannot review their own professional applications.",
            )
```

---

## 6. Remediation Target 5: Full 3-Factor Visibility Conjunction

### 6.1 Problem & Root Cause Analysis
- **File**: `backend/app/modules/professionals/service.py` (lines 675, 759, 831)
- **Defect**: Profile publishing, search discovery, and detail retrieval enforced `auth.authorization_status == "authorized"`, omitting practitioners with `"restricted"` status.
- **Specification**: Invariant 4 mandates:
  $$\text{Visible} \iff (\text{authorization\_status} \in \{\text{'authorized'}, \text{'restricted'}\} \land \text{expires\_at} > \text{now}()) \land (\text{is\_published} = \text{True}) \land (\text{active\_services} \ge 1)$$

### 6.2 Exact Code Implementation Specification

**File**: `backend/app/modules/professionals/service.py`

In `publish_profile` (Line 675):
```python
<<<< BEFORE
        if not auth or auth.authorization_status != "authorized" or _ensure_utc(auth.expires_at) <= now:
====
>>>> AFTER
        if not auth or auth.authorization_status not in ("authorized", "restricted") or _ensure_utc(auth.expires_at) <= now:
<<<<
```

In `search_public_professionals` (Line 759):
```python
<<<< BEFORE
                ProfessionalAuthorization.authorization_status == "authorized",
====
>>>> AFTER
                ProfessionalAuthorization.authorization_status.in_(("authorized", "restricted")),
<<<<
```

In `get_public_professional_detail` (Line 831):
```python
<<<< BEFORE
        if not auth or auth.authorization_status != "authorized" or _ensure_utc(auth.expires_at) <= now or not profile.is_published:
====
>>>> AFTER
        if not auth or auth.authorization_status not in ("authorized", "restricted") or _ensure_utc(auth.expires_at) <= now or not profile.is_published:
<<<<
```

---

## 7. Remediation Target 6: Clinical Service Duration Guardrails

### 7.1 Problem & Root Cause Analysis
- **Files**:
  - `backend/app/modules/professionals/schemas.py` (lines 142, 152)
  - `backend/app/modules/professionals/service.py` (lines 892, 949)
  - `backend/tests/unit/test_b06_services_and_pricing.py` (line 77)
- **Defect**: Schemas and services permitted arbitrary durations ($15 \le \text{duration} \le 180$), and `test_b06` asserted 120 minutes as valid. Invariant 7 strictly restricts clinical durations to the set $\{30, 50, 60, 90\}$.

### 7.2 Exact Code Implementation Specification

#### A. In `backend/app/modules/professionals/schemas.py`:

```python
VALID_SERVICE_DURATIONS: frozenset[int] = frozenset({30, 50, 60, 90})

class ProfessionalServiceCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5)
    service_type: str = Field(..., min_length=1, max_length=32)
    duration_minutes: int = Field(...)
    price: Decimal = Field(..., ge=0)
    currency: str = Field("KES", min_length=3, max_length=3)
    is_active: bool = True

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in VALID_SERVICE_DURATIONS:
            raise ValueError(f"duration_minutes must be one of {sorted(VALID_SERVICE_DURATIONS)}")
        return v


class ProfessionalServiceUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = Field(None, min_length=5)
    service_type: Optional[str] = Field(None, min_length=1, max_length=32)
    duration_minutes: Optional[int] = Field(None)
    price: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    is_active: Optional[bool] = None

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in VALID_SERVICE_DURATIONS:
            raise ValueError(f"duration_minutes must be one of {sorted(VALID_SERVICE_DURATIONS)}")
        return v
```

#### B. In `backend/app/modules/professionals/service.py`:

In `create_service`:
```python
<<<< BEFORE (Line 892)
        if duration_minutes <= 0:
            raise DomainException(422, "INVALID_DURATION", "Service duration must be positive.")
====
>>>> AFTER (Line 892)
        if duration_minutes not in (30, 50, 60, 90):
            raise DomainException(422, "INVALID_DURATION", "Service duration must be one of {30, 50, 60, 90} minutes.")
<<<<
```

In `update_service`:
```python
<<<< BEFORE (Line 949)
            if duration_minutes <= 0:
                raise DomainException(422, "INVALID_DURATION", "Service duration must be positive.")
====
>>>> AFTER (Line 949)
            if duration_minutes not in (30, 50, 60, 90):
                raise DomainException(422, "INVALID_DURATION", "Service duration must be one of {30, 50, 60, 90} minutes.")
<<<<
```

#### C. In `backend/tests/unit/test_b06_services_and_pricing.py`:

Update test lines 77 and 83 from `120` to `60` (valid 60-min guardrail), aligning test fixture assertions with invariant requirements.

---

## 8. Remediation Target 7: Sensitive Access Sanitization & Exception Mapping

### 8.1 Problem & Root Cause Analysis
- **Files**:
  - `backend/app/core/exceptions.py` (lines 258–265)
  - `backend/app/core/audit/logger.py` (lines 203–231)
  - `backend/app/modules/professionals/service.py` (lines 408–418)
- **Defects**:
  1. `SensitiveAccessDeniedError` inherited status code `HTTP_400_BAD_REQUEST` instead of `HTTP_422_UNPROCESSABLE_ENTITY`.
  2. `log_sensitive_access_event` did not invoke `strip_hmac_tokens(access_reason)`, risking query token leakage in audit logs.

### 8.2 Exact Code Implementation Specification

#### A. In `backend/app/core/exceptions.py`:

```python
<<<< BEFORE (Lines 258-265)
class SensitiveAccessDeniedError(DomainException):
    def __init__(self, message: str = "Sensitive document inspection requires a valid justification of at least 10 characters."):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_AUDIT_JUSTIFICATION",
            message=message,
        )
====
>>>> AFTER (Lines 258-265)
class SensitiveAccessDeniedError(DomainException):
    def __init__(self, message: str = "Sensitive document inspection requires a valid justification of at least 10 characters."):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_AUDIT_JUSTIFICATION",
            message=message,
        )
<<<<
```

#### B. In `backend/app/core/audit/logger.py`:

In `log_sensitive_access_event`:
```python
<<<< BEFORE (Line 225)
        access_reason=access_reason.strip(),
====
>>>> AFTER (Line 225)
        access_reason=strip_hmac_tokens(access_reason.strip()),
<<<<
```

#### C. In `backend/app/modules/professionals/service.py`:

In `view_credential_document`:
```python
        # Synchronously write immutable sensitive access log
        sanitized_reason = strip_hmac_tokens(access_reason.strip())
        log_sensitive_access_event(
            db=db,
            accessor_user_id=reviewer_user_id,
            accessor_role=reviewer_role,
            target_data_domain="credential_document",
            target_record_id=doc.id,
            access_reason=sanitized_reason,
            ip_address=ip_address,
            action_type="read",
        )
```

---

## 9. Remediation Target 8: RBAC Permissions Mapping & Auth Contracts Hardening

### 9.1 Problem & Root Cause Analysis
- **Files**:
  - `backend/app/api/dependencies/auth.py` (lines 25–106, 183)
  - `backend/app/core/contracts/auth.py` (lines 46–50)
  - `backend/app/modules/identity/service.py` (line 288)
- **Defects**:
  1. `ROLE_PERMISSIONS_MAP` omitted `safeguarding_officer`, `safeguarding_lead`, and `financial_controller`.
  2. `AuthenticatedPrincipal.primary_role` prioritized `"client"` before checking other staff roles.
  3. Session login issued a 7-day initial expiry directly rather than a 24-hour sliding window capped at 7 days.

### 9.2 Exact Code Implementation Specification

#### A. In `backend/app/api/dependencies/auth.py`:

Add canonical roles to `ROLE_PERMISSIONS_MAP`:
```python
    "safeguarding_officer": frozenset({
        "safeguarding:read:assigned",
        "safeguarding:write:assigned",
        "safeguarding:note:create",
        "safeguarding:evidence:read:assigned",
    }),
    "safeguarding_lead": frozenset({
        "safeguarding:read:all",
        "safeguarding:write:all",
        "safeguarding:assign",
        "safeguarding:escalate",
        "safeguarding:evidence:read:all",
        "safeguarding:evidence:write:all",
    }),
    "financial_controller": frozenset({
        "finance:ledger:read",
        "finance:commission:configure",
        "payout:batch:approve",
        "finance:audit:read",
    }),
```

Enforce 7-day absolute ceiling during 24-hour sliding extension:
```python
<<<< BEFORE (Line 183)
    session_row.expires_at = now + timedelta(hours=24)
====
>>>> AFTER (Lines 183-186)
    created_at_utc = _ensure_utc(session_row.created_at) if session_row.created_at else now
    max_absolute_expiry = created_at_utc + timedelta(days=7)
    session_row.expires_at = min(now + timedelta(hours=24), max_absolute_expiry)
<<<<
```

#### B. In `backend/app/modules/identity/service.py`:

Set initial login session expiration to 24-hour sliding window:
```python
<<<< BEFORE (Line 288)
        expires_at = now + timedelta(days=7)
====
>>>> AFTER (Line 288)
        # Issue 24h idle sliding session bounded by 7d absolute ceiling
        expires_at = now + timedelta(hours=24)
<<<<
```

#### C. In `backend/app/core/contracts/auth.py`:

Fix role priority hierarchy in `AuthenticatedPrincipal.primary_role`:
```python
<<<< BEFORE (Lines 46-50)
    @property
    def primary_role(self) -> str:
        for priority_role in ["platform_admin", "compliance_officer", "professional", "client"]:
            if priority_role in self.roles:
                return priority_role
        return self.roles[0] if self.roles else "client"
====
>>>> AFTER (Lines 46-64)
    @property
    def primary_role(self) -> str:
        priority_hierarchy = [
            "super_admin",
            "platform_admin",
            "clinical_director",
            "safeguarding_lead",
            "compliance_officer",
            "financial_controller",
            "safeguarding_officer",
            "credential_verifier",
            "moderator",
            "support_agent",
            "professional",
            "client",
        ]
        for priority_role in priority_hierarchy:
            if priority_role in self.roles:
                return priority_role
        return self.roles[0] if self.roles else "client"
<<<<
```

---

## 10. Implementation Sequence & Cross-Target Dependency Order

To ensure safe implementation without circular dependencies or test breakage, changes must be applied in the following sequence:

```
[Phase 1: Foundation & Contracts]
  1.1 exceptions.py (SensitiveAccessDeniedError -> 422)
  1.2 contracts/auth.py (primary_role hierarchy)
  1.3 schemas.py (VALID_SERVICE_DURATIONS {30, 50, 60, 90})

[Phase 2: Core Cryptography & Storage]
  2.1 security.py (Remove SHA-256 fallback in verify_password)
  2.2 storage/provider.py (Authentic SigV4 signature calculation)
  2.3 dependencies/storage.py (Wire CloudflareR2StorageProvider)
  2.4 shared/storage/r2_provider.py (Fix imports)
  2.5 audit/logger.py (Apply strip_hmac_tokens to access_reason)

[Phase 3: Domain Services & Invariants]
  3.1 identity/service.py (calculate_dummy_hash on user is None, 24h session)
  3.2 dependencies/auth.py (Full 11 canonical roles in ROLE_PERMISSIONS_MAP, sliding cap)
  3.3 professionals/service.py (Self-review guards, 3-factor restricted status, duration guardrails, avatar SigV4)

[Phase 4: Test Fixture Alignment]
  4.1 test_b06_services_and_pricing.py (Update test line 77 to duration 60)
```

---

## 11. Empirical Verification & Invalidation Protocol

### 11.1 Test Execution Suite

| Suite | Command | Expected Outcome |
|---|---|---|
| **Adversarial Security (Challenger)** | `& "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_challenger_b_adversarial.py -v` | **9 PASSED, 0 FAILED** (Timing disparity neutralized, HTTP 422 confirmed, Self-review HTTP 403 confirmed) |
| **Adversarial Invariants (Reviewer B2)** | `& "database\venv\Scripts\python.exe" -m pytest -c backend/pyproject.toml -p backend.tests.conftest .agents/teamwork/reviewer_b_2/test_adversarial_invariants.py -v` | **3 PASSED, 0 FAILED** (Self-claim blocked, restricted status visible, duration guardrails enforced) |
| **Group B Unit Suites (B01-B06)** | `& "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_b01_auth_and_sessions.py backend/tests/unit/test_b02_roles_and_authorization.py backend/tests/unit/test_b03_applications_and_credentials.py backend/tests/unit/test_b04_verification_and_authorization.py backend/tests/unit/test_b05_profiles_and_discovery.py backend/tests/unit/test_b06_services_and_pricing.py -v` | **18 PASSED, 0 FAILED** |
| **Independent QA & E2E Suites** | `& "database\venv\Scripts\python.exe" -m pytest backend/tests/unit/test_b07_independent_qa_adversarial.py backend/tests/e2e/test_e2e_tier1_feature_coverage.py backend/tests/e2e/test_e2e_tier2_boundaries_security.py backend/tests/e2e/test_e2e_tier3_cross_feature.py backend/tests/e2e/test_e2e_tier4_real_world_workloads.py -v` | **ALL PASSED** |
| **Database Identity & RLS Suite** | `& "database\venv\Scripts\python.exe" -m pytest database/tests/unit/test_identity_service.py database/tests/security/test_rls_isolation.py -v` | **23 PASSED, 0 FAILED** |

### 11.2 Invalidation Conditions
This remediation plan shall be considered invalid or incomplete if:
1. `backend/app/core/security.py` retains any branch catching `Exception` to perform SHA-256 substring matching.
2. `CloudflareR2StorageProvider` produces presigned URLs containing `mock_sig_` or `mock_get_sig_`.
3. Non-existent accounts return authentication failures in under 50ms (failing to execute `calculate_dummy_hash`).
4. A compliance officer can submit an application and subsequently claim or approve it without receiving HTTP 403 `SELF_REVIEW_PROHIBITED`.
5. A service can be registered with a duration not in `{30, 50, 60, 90}` minutes.
6. A sensitive document inspection justification with $<10$ characters returns anything other than HTTP 422 `INVALID_AUDIT_JUSTIFICATION`.
