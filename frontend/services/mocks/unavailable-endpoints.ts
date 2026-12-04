import { generateCorrelationId } from "@/lib/utils/correlation";
import type { ApiResult } from "@/types/api";
import type {
  AdminOverviewKpiSummaryDTO,
  ProfessionalCategoryDTO,
} from "@/types/domain";
import {
  assertDevMockAllowed,
  assertPublicShowcaseAllowed,
  resolveShowcaseSource,
} from "./guard";

/**
 * Development-Only Mock Adapters for Unavailable / Unimplemented Backend Endpoints
 *
 * Documented in PH-IMPL-003 (BACKEND_AUDIT.md & FEATURE_CAPABILITY_MATRIX.md):
 * - GET /api/v1/professionals/categories (seeded in DB only; no router endpoint -> 404)
 * - GET /api/v1/administration/dashboard/kpis (admin KPI endpoints not yet built -> 404)
 * - GET /api/v1/communication/preferences (only PUT /preferences exists as a no-op stub)
 * - POST /api/v1/public/contact & GET /api/v1/public/faqs (missing -> 404; see ./public-website.ts)
 *
 * Every response carries `source: "dev-mock"` so callers can visually badge it
 * and never mistake mock data for live PostgreSQL data.
 */

const SEEDED_CATEGORIES_MIRROR: ProfessionalCategoryDTO[] = [
  {
    id: "00000000-0000-4000-8000-000000000101",
    slug: "clinical-psychologist",
    name: "Clinical Psychologist",
    description: "Licensed psychological assessment and evidence-based therapy.",
  },
  {
    id: "00000000-0000-4000-8000-000000000102",
    slug: "counselling-psychologist",
    name: "Counselling Psychologist",
    description: "Supportive counselling for life transitions, stress, and relationships.",
  },
  {
    id: "00000000-0000-4000-8000-000000000103",
    slug: "marriage-family-therapist",
    name: "Marriage & Family Therapist",
    description: "Systemic relational, couples, and family therapy.",
  },
  {
    id: "00000000-0000-4000-8000-000000000104",
    slug: "child-adolescent-specialist",
    name: "Child & Adolescent Specialist",
    description: "Age-appropriate mental wellness support for adolescents (13-17) and families.",
  },
  {
    id: "00000000-0000-4000-8000-000000000105",
    slug: "trauma-grief-counsellor",
    name: "Trauma & Grief Counsellor",
    description: "Trauma-informed psychological care and bereavement support.",
  },
];

export function mockGetProfessionalCategories(): ApiResult<
  ProfessionalCategoryDTO[]
> {
  assertPublicShowcaseAllowed("GET /api/v1/professionals/categories");
  return {
    data: SEEDED_CATEGORIES_MIRROR,
    status: 200,
    correlationId: generateCorrelationId(),
    source: resolveShowcaseSource(),
  };
}

export function mockGetAdminOverviewKpis(): ApiResult<AdminOverviewKpiSummaryDTO> {
  assertDevMockAllowed("GET /api/v1/administration/dashboard/kpis");
  return {
    data: {
      total_users: null,
      active_professionals: null,
      pending_applications: null,
      active_bookings: null,
      note: "Development mock placeholder: backend admin KPI endpoint is pending implementation (PH-IMPL-003 RISK-07).",
    },
    status: 200,
    correlationId: generateCorrelationId(),
    source: "dev-mock",
  };
}

export interface NotificationPreferencesDTO {
  email_enabled: boolean;
  sms_enabled: boolean;
  in_app_enabled: boolean;
  security_alerts_locked: boolean;
}

export function mockGetNotificationPreferences(): ApiResult<NotificationPreferencesDTO> {
  assertDevMockAllowed("GET /api/v1/communication/preferences");
  return {
    data: {
      email_enabled: true,
      sms_enabled: false,
      in_app_enabled: true,
      security_alerts_locked: true,
    },
    status: 200,
    correlationId: generateCorrelationId(),
    source: "dev-mock",
  };
}
