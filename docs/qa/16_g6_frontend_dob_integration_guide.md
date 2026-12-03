# PsychHub Workstream BE-WS14 / Gate G6: Frontend Date of Birth Integration Guide

**Document Reference:** `PSYCHHUB-QA-WS14-16-FRONTEND-DOB-INTEGRATION-GUIDE`  
**Classification:** Frontend Engineering Specification & Implementation Standard  
**Governing Baseline:** PsychHub Partner Requirements & Business Rules Specification v1.0 & KDPA 2019  
**Target Consumer:** Frontend Engineering Teams (Web Client, Mobile App, Professional Portal)  
**Date:** 2026-11-24  
**Status:** Approved  

---

## 1. Executive Summary & Objective

In compliance with the **approved PsychHub Partner Requirements v1.0** and the **Kenya Data Protection Act (KDPA) 2019**, all user registrations on PsychHub must collect and strictly validate the user's Date of Birth (DOB). 

Key governing rules:
1. **Mandatory DOB:** Date of birth is strictly mandatory on all registration pathways.
2. **Absolute Under-13 Prohibition:** Individuals under the age of 13 are strictly ineligible to register on PsychHub. Registrations with age < 13 are rejected.
3. **Adolescent Direct Self-Consent (13–17):** Minors aged 13 to 17 are permitted direct self-consent under platform safeguarding guidelines without requiring guardian proxy fields or third-party credential gates.
4. **Adult Classification (18+):** Users aged 18 and older are classified into the adult bracket (`18+`).

This document provides frontend engineers with the authoritative contract, TypeScript types, validation logic, date picker recommendations, and error handling patterns to implement across all client registration flows.

---

## 2. API Registration Contract

- **Endpoint:** `POST /api/v1/auth/register`
- **Content-Type:** `application/json`
- **Specification:** `docs/specifications/openapi.json` (`#/components/schemas/RegisterRequest`)

### 2.1 Request Payload Schema (TypeScript Interface)

```typescript
export interface RegisterRequest {
  email: string; // Valid email string
  password: string; // Min 12 chars, upper, lower, digit, special
  first_name: string; // 1-100 characters
  last_name: string; // 1-100 characters
  date_of_birth: string; // ISO 8601 YYYY-MM-DD (e.g., "1995-06-15")
  phone_number?: string | null;
  account_intent?: 'client' | 'professional'; // Default 'client'
  timezone?: string; // Default 'Africa/Nairobi'
  locale?: string; // Default 'en-KE'
}

export interface RegisterResponse {
  user_id: string; // UUID
  email: string;
  account_status: string; // "pending_verification"
  email_verified: boolean; // false
  message: string;
}
```

---

## 3. Client-Side Age Calculation & Validation Logic

The frontend MUST perform client-side pre-validation that mirrors backend authoritative logic:

```typescript
/**
 * Calculates user age in complete years given an ISO YYYY-MM-DD string.
 * Accurately accounts for leap years, month, and day boundaries.
 */
export function calculateAge(dobString: string): number {
  if (!dobString) return 0;
  const parts = dobString.split('-').map(Number);
  if (parts.length !== 3) return 0;
  const [year, month, day] = parts;
  const today = new Date();
  
  const currentYear = today.getFullYear();
  const currentMonth = today.getMonth() + 1; // 1-indexed
  const currentDay = today.getDate();

  let age = currentYear - year;
  if (currentMonth < month || (currentMonth === month && currentDay < day)) {
    age--;
  }
  return age;
}

export interface DOBValidationResult {
  isValid: boolean;
  ageBracket?: '13-17' | '18+';
  errorMessage?: string;
}

export function validateDateOfBirth(dobString: string): DOBValidationResult {
  if (!dobString || dobString.trim() === '') {
    return {
      isValid: false,
      errorMessage: 'Date of birth is mandatory.',
    };
  }

  // Format check YYYY-MM-DD
  const regex = /^\d{4}-\d{2}-\d{2}$/;
  if (!regex.test(dobString)) {
    return {
      isValid: false,
      errorMessage: 'Date of birth must be in YYYY-MM-DD format.',
    };
  }

  const parts = dobString.split('-').map(Number);
  const [year, month, day] = parts;
  const today = new Date();
  const dobDate = new Date(year, month - 1, day);

  if (isNaN(dobDate.getTime())) {
    return {
      isValid: false,
      errorMessage: 'Please enter a valid calendar date.',
    };
  }

  // Prevent future dates
  const todayStart = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  if (dobDate > todayStart) {
    return {
      isValid: false,
      errorMessage: 'Date of birth cannot be in the future.',
    };
  }

  // Prevent pre-1900 dates
  if (year < 1900) {
    return {
      isValid: false,
      errorMessage: 'Date of birth must be on or after 1900-01-01.',
    };
  }

  const age = calculateAge(dobString);

  // Strict minimum age 13
  if (age < 13) {
    return {
      isValid: false,
      errorMessage: 'You must be at least 13 years old to register on PsychHub.',
    };
  }

  return {
    isValid: true,
    ageBracket: age < 18 ? '13-17' : '18+',
  };
}
```

---

## 4. UI/UX Form Component Design

### 4.1 HTML Input Attributes
To ensure mobile and desktop usability, configure native HTML constraints:

```html
<label for="date_of_birth" class="form-label required">
  Date of Birth
  <span class="required-asterisk">*</span>
</label>
<input
  id="date_of_birth"
  name="date_of_birth"
  type="date"
  class="form-control"
  required
  min="1900-01-01"
  max="[TODAY_MINUS_13_YEARS]"
  aria-describedby="dob-helper"
  aria-required="true"
/>
<div id="dob-helper" class="form-text">
  You must be 13 years of age or older to use PsychHub.
</div>
```

### 4.2 Maximum Selectable Date
Compute `max` dynamically on component mount:
```typescript
const today = new Date();
const maxEligibleDate = new Date(
  today.getFullYear() - 13,
  today.getMonth(),
  today.getDate()
).toISOString().split('T')[0];
// Sets max="2013-11-24" (for today = 2026-11-24)
```

---

## 5. Backend Error Code Mapping & Handling

When backend rejects registration, it returns standard RFC 7807 / FastAPI HTTP 422 envelopes. Frontend clients MUST intercept and display user-friendly messages:

| HTTP Status | Backend Error Code | Backend Message | Recommended Frontend Display Message |
|---|---|---|---|
| `422` | `MISSING_DATE_OF_BIRTH` | Date of birth is mandatory for registration. | "Please enter your date of birth." |
| `422` | `INVALID_DATE_OF_BIRTH` | Date of birth cannot be in the future. | "Date of birth cannot be in the future." |
| `422` | `INELIGIBLE_AGE` | Users under 13 are not eligible to register on PsychHub. | "You must be at least 13 years old to register on PsychHub. If you need immediate mental health support, please contact child support hotlines." |
| `422` | `VALIDATION_ERROR` (Pydantic) | Value error / Field required | "Please provide a valid date of birth (YYYY-MM-DD)." |

---

## 6. Safeguarding Notice for Adolescents (13–17)

When `calculateAge(dob)` returns between 13 and 17, display a positive safeguarding notice:
> **Notice for Adolescents:** "Welcome to PsychHub. As an adolescent aged 13–17, you are registering with direct personal access to certified mental health support. Your privacy is safeguarded under PsychHub clinical confidentiality guidelines."

---

## 7. Sign-off & Gate G6 Verification

- [x] OpenAPI 3.1.0 schema generated at `docs/specifications/openapi.json`.
- [x] Mandatory `date_of_birth` validated in backend Pydantic schema and service persistence layer.
- [x] Unit and boundary tests passing across age 12, 13, 17, 18, and leap/birthday boundaries.
- [x] Client-side implementation guide and TypeScript contracts published.
