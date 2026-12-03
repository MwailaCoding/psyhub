/**
 * Core PsychHub Domain DTO Types (aligned with live OpenAPI schema & backend Pydantic schemas)
 */

export interface HealthLiveResponse {
  status: "alive" | string;
}

export interface HealthReadyResponse {
  status: "ready" | "unready" | string;
  detail?: string;
  checks: Record<string, string>;
}

/**
 * Matches backend/app/modules/professionals/schemas.py -> ProfessionalServiceDTO
 * and backend/app/modules/bookings/schemas.py -> ProfessionalServiceDTO.
 */
export interface PublicServiceItemDTO {
  id: string;
  professional_profile_id: string;
  title: string;
  description: string;
  service_type: string;
  duration_minutes: number;
  price: string;
  currency: string;
  is_active: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

/**
 * Matches backend/app/modules/professionals/schemas.py -> PublicProfessionalItemDTO
 */
export interface PublicProfessionalItemDTO {
  id: string;
  slug?: string | null;
  professional_title: string;
  headline?: string | null;
  bio: string;
  avatar_url?: string | null;
  consultation_duration_minutes: number;
  default_hourly_rate: string;
  currency: string;
  category_name?: string | null;
  active_services_count: number;
}

/**
 * Matches backend/app/modules/professionals/schemas.py -> PublicProfessionalDetailDTO
 */
export interface PublicProfessionalDetailDTO extends PublicProfessionalItemDTO {
  services: PublicServiceItemDTO[];
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> PublicCreatorSummaryDTO
 * Note: Backend requires `profile_id: UUID` (NOT `id`) and nullable `professional_title`.
 */
export interface PublicCreatorSummaryDTO {
  profile_id: string;
  professional_title?: string | null;
  headline?: string | null;
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> PublicProgrammeSummaryDTO
 */
export interface PublicProgrammeSummaryDTO {
  id: string;
  slug: string;
  title: string;
  summary?: string | null;
  pricing_type: string;
  price: string;
  currency: string;
  difficulty_level?: string | null;
  publication_status: string;
  published_at?: string | null;
  modules_count: number;
  lessons_count: number;
  creator: PublicCreatorSummaryDTO;
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> PublicSyllabusLessonDTO
 */
export interface PublicSyllabusLessonDTO {
  id: string;
  slug: string;
  title: string;
  content_type: string;
  duration_seconds?: number | null;
  display_order: number;
  is_preview: boolean;
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> PublicSyllabusModuleDTO
 */
export interface PublicSyllabusModuleDTO {
  id: string;
  title: string;
  description?: string | null;
  display_order: number;
  lessons: PublicSyllabusLessonDTO[];
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> PublicProgrammeDetailDTO
 */
export interface PublicProgrammeDetailDTO {
  id: string;
  slug: string;
  title: string;
  summary?: string | null;
  description?: string | null;
  pricing_type: string;
  price: string;
  currency: string;
  difficulty_level?: string | null;
  publication_status: string;
  published_at?: string | null;
  creator: PublicCreatorSummaryDTO;
  modules: PublicSyllabusModuleDTO[];
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> EntitlementCheckResponse
 */
export interface PublicProgrammeAccessDTO {
  has_access: boolean;
  is_entitled: boolean;
  reason: string;
  enrolment_id?: string | null;
  enrolment_status?: string | null;
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> PreviewLessonDetailDTO
 */
export interface LessonPreviewDTO {
  id: string;
  module_id: string;
  programme_slug: string;
  slug: string;
  title: string;
  content_type: string;
  body_content?: string | null;
  media_stream_url?: string | null;
  duration_seconds?: number | null;
  is_preview: boolean;
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> EnrolmentActionResponse
 */
export interface ProgrammeEnrolmentActionDTO {
  enrolment_id: string;
  user_id: string;
  programme_id: string;
  programme_slug: string;
  enrolment_type: string;
  status: string;
  enrolled_at: string;
  completed_at?: string | null;
  progress_percentage: string;
  message: string;
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> CheckoutInitRequest
 */
export interface ProgrammeCheckoutRequest {
  idempotency_key?: string | null;
  return_url?: string | null;
}

/**
 * Matches backend/app/modules/marketplace/schemas.py -> CheckoutInitResponse
 */
export interface ProgrammeCheckoutInitDTO {
  status: string;
  programme_id: string;
  programme_slug: string;
  financial_obligation_id?: string | null;
  enrolment_id?: string | null;
  amount: string;
  currency: string;
  message: string;
}

/**
 * Matches backend/app/modules/administration/schemas.py -> AnnouncementDTO
 */
export interface ActiveAnnouncementDTO {
  id: string;
  title: string;
  body: string;
  announcement_type: "info" | "warning" | "maintenance" | "feature" | string;
  target_audience: "all" | "professionals" | "clients" | "staff" | string;
  is_active: boolean;
  starts_at: string;
  ends_at?: string | null;
  created_by_user_id: string;
  created_at: string;
}

/**
 * Matches backend/app/modules/administration/schemas.py -> PrivacyNoticeVersionDTO
 */
export interface PrivacyNoticeVersionDTO {
  id: string;
  version_label: string;
  content: string;
  effective_date: string;
  is_active: boolean;
  created_at: string;
}

/**
 * Non-crashing status result for GET /api/v1/administration/privacy-notices/active
 * when anonymous visitors receive 401 UNAUTHORIZED.
 */
export interface PublicPrivacyNoticeStatusDTO {
  available: boolean;
  requiresAuth: boolean;
  notice: PrivacyNoticeVersionDTO | null;
  statusCode: number;
  errorCode?: string;
  message?: string;
  correlationId: string;
}

/**
 * Public website Contact Enquiry contract (PUB-10; POST /api/v1/public/contact currently 404 in backend).
 */
export type ContactEnquiryCategory =
  | "general"
  | "professional-services"
  | "booking"
  | "programmes"
  | "payments"
  | "account"
  | "technical"
  | "other";

export interface ContactEnquiryRequest {
  full_name: string;
  email: string;
  category: ContactEnquiryCategory | string;
  subject: string;
  message: string;
}

export interface ContactEnquiryResponseDTO {
  reference_id: string;
  status: string;
  submitted_at: string;
  message: string;
}

/**
 * Public website FAQ contract (PUB-09; GET /api/v1/public/faqs currently 404 in backend).
 */
export type PublicFaqCategorySlug =
  | "general"
  | "professional-support"
  | "learning-programmes"
  | "account-access"
  | "payments-billing"
  | "privacy-security";

export interface PublicFaqItemDTO {
  id: string;
  category: PublicFaqCategorySlug | string;
  question: string;
  answer: string;
}

export interface BookingSummaryDTO {
  id: string;
  booking_reference: string;
  client_user_id: string;
  professional_profile_id: string;
  service_id: string;
  start_time: string;
  end_time: string;
  price_snapshot: string;
  booking_type: string;
  status: string;
  slot_reservation_id?: string | null;
  created_at: string;
}

export interface NotificationDeliveryDTO {
  id: string;
  channel: string;
  status: string;
  sent_at?: string | null;
}

export interface NotificationDTO {
  id: string;
  user_id: string;
  template_id?: string | null;
  notification_type: string;
  title: string;
  body: string;
  action_url?: string | null;
  is_read: boolean;
  read_at?: string | null;
  created_at: string;
  deliveries: NotificationDeliveryDTO[];
}

export interface ProfessionalCategoryDTO {
  id: string;
  slug: string;
  name: string;
  description: string;
}

export interface AdminOverviewKpiSummaryDTO {
  total_users: number | null;
  active_professionals: number | null;
  pending_applications: number | null;
  active_bookings: number | null;
  note: string;
}
