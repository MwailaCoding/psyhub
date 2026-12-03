/**
 * Core PsychHub Domain DTO Types (aligned with live OpenAPI schema)
 */

export interface HealthLiveResponse {
  status: "alive" | string;
}

export interface HealthReadyResponse {
  status: "ready" | "unready" | string;
  detail?: string;
  checks: Record<string, string>;
}

export interface PublicProfessionalItemDTO {
  id: string;
  professional_title: string;
  headline?: string | null;
  bio: string;
  consultation_duration_minutes: number;
  default_hourly_rate: string;
  currency: string;
  category_name?: string | null;
  active_services_count: number;
}

export interface PublicCreatorSummaryDTO {
  id: string;
  professional_title: string;
  headline?: string | null;
}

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
