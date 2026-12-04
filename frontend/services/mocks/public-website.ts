import { generateCorrelationId } from "@/lib/utils/correlation";
import type { ApiResult, PaginatedApiResult } from "@/types/api";
import type {
  ActiveAnnouncementDTO,
  ContactEnquiryRequest,
  ContactEnquiryResponseDTO,
  LessonPreviewDTO,
  PublicFaqItemDTO,
  PublicProfessionalDetailDTO,
  PublicProfessionalItemDTO,
  PublicProgrammeAccessDTO,
  PublicProgrammeDetailDTO,
  PublicProgrammeSummaryDTO,
} from "@/types/domain";
import {
  assertDevMockAllowed,
  assertPublicShowcaseAllowed,
  isPublicPreviewEnabled,
  resolveShowcaseSource,
} from "./guard";

/**
 * Isolated Development-Only Public Website Populated Fixtures
 *
 * GOVERNANCE & INTEGRITY RULES:
 * - Every mock helper invokes `assertDevMockAllowed(...)` so these fixtures are
 *   strictly unreachable in staging, production, or when mocks are disabled.
 * - Every response carries `source: "dev-mock"`.
 * - Fixtures mirror ONLY verified backend DTO fields (never fabricated credential
 *   numbers, star ratings, user reviews, clinical diagnoses, or legal promises).
 */

export const DEV_MOCK_PUBLIC_PROFESSIONALS: readonly PublicProfessionalDetailDTO[] =
  [
    {
      id: "10000000-0000-4000-8000-000000000101",
      slug: "dr-grace-mwangi",
      professional_title: "Dr. Grace Mwangi — Clinical Psychologist",
      headline:
        "Evidence-based psychological support for stress, anxiety, and life transitions.",
      bio: "Supports adults and young people navigating anxiety, burnout, and major life changes through structured, collaborative online sessions.",
      avatar_url: null,
      consultation_duration_minutes: 50,
      default_hourly_rate: "3500.00",
      currency: "KES",
      category_name: "Clinical Psychologist",
      active_services_count: 2,
      services: [
        {
          id: "20000000-0000-4000-8000-000000000201",
          professional_profile_id: "10000000-0000-4000-8000-000000000101",
          title: "Initial Psychological Consultation",
          description:
            "A 50-minute introductory online consultation to explore your goals and suitable support options.",
          service_type: "individual_consultation",
          duration_minutes: 50,
          price: "3500.00",
          currency: "KES",
          is_active: true,
          created_at: "2026-11-01T08:00:00Z",
          updated_at: "2026-11-15T10:00:00Z",
        },
        {
          id: "20000000-0000-4000-8000-000000000202",
          professional_profile_id: "10000000-0000-4000-8000-000000000101",
          title: "Brief Stress Check-In",
          description:
            "A focused 30-minute follow-up session for ongoing stress management planning.",
          service_type: "follow_up",
          duration_minutes: 30,
          price: "2200.00",
          currency: "KES",
          is_active: true,
          created_at: "2026-11-01T08:00:00Z",
          updated_at: "2026-11-15T10:00:00Z",
        },
      ],
    },
    {
      id: "10000000-0000-4000-8000-000000000102",
      slug: "david-ochieng",
      professional_title: "David Ochieng — Counselling Psychologist",
      headline:
        "Supportive online counselling for relationships, grief, and workplace wellbeing.",
      bio: "Works collaboratively with adults seeking practical reflection tools for interpersonal communication, grief support, and emotional resilience.",
      avatar_url: null,
      consultation_duration_minutes: 60,
      default_hourly_rate: "3000.00",
      currency: "KES",
      category_name: "Counselling Psychologist",
      active_services_count: 1,
      services: [
        {
          id: "20000000-0000-4000-8000-000000000203",
          professional_profile_id: "10000000-0000-4000-8000-000000000102",
          title: "Individual Counselling Session",
          description:
            "A 60-minute structured online counselling session tailored to personal wellbeing priorities.",
          service_type: "individual_consultation",
          duration_minutes: 60,
          price: "3000.00",
          currency: "KES",
          is_active: true,
          created_at: "2026-11-02T09:00:00Z",
          updated_at: "2026-11-16T11:00:00Z",
        },
      ],
    },
    {
      id: "10000000-0000-4000-8000-000000000103",
      slug: "amina-hassan",
      professional_title: "Amina Hassan — Child & Adolescent Specialist",
      headline:
        "Age-appropriate mental wellbeing support for adolescents (13–17) and families.",
      bio: "Provides calm, structured guidance for adolescents aged 13–17 and parents/caregivers navigating school pressure and emotional regulation.",
      avatar_url: null,
      consultation_duration_minutes: 50,
      default_hourly_rate: "2800.00",
      currency: "KES",
      category_name: "Child & Adolescent Specialist",
      active_services_count: 1,
      services: [
        {
          id: "20000000-0000-4000-8000-000000000204",
          professional_profile_id: "10000000-0000-4000-8000-000000000103",
          title: "Adolescent Wellbeing Consultation",
          description:
            "A 50-minute online consultation designed for young people aged 13–17.",
          service_type: "adolescent_consultation",
          duration_minutes: 50,
          price: "2800.00",
          currency: "KES",
          is_active: true,
          created_at: "2026-11-03T09:00:00Z",
          updated_at: "2026-11-18T12:00:00Z",
        },
      ],
    },
  ];

export const DEV_MOCK_PUBLIC_PROGRAMMES: readonly PublicProgrammeDetailDTO[] = [
  {
    id: "30000000-0000-4000-8000-000000000301",
    slug: "foundations-of-everyday-stress-balance",
    title: "Foundations of Everyday Stress Balance",
    summary:
      "A self-paced introductory learning programme exploring practical stress-awareness habits and grounding routines.",
    description:
      "Learn structured, everyday strategies to recognise stress signals early and build sustainable rest and boundary routines at your own pace. Educational programme only; not a substitute for clinical care.",
    pricing_type: "free",
    price: "0.00",
    currency: "KES",
    difficulty_level: "beginner",
    publication_status: "published",
    published_at: "2026-11-10T08:00:00Z",
    creator: {
      profile_id: "10000000-0000-4000-8000-000000000101",
      professional_title: "Dr. Grace Mwangi — Clinical Psychologist",
      headline:
        "Evidence-based psychological support for stress, anxiety, and life transitions.",
    },
    modules: [
      {
        id: "40000000-0000-4000-8000-000000000401",
        title: "Understanding Stress Signals",
        description:
          "Recognise everyday physical, emotional, and cognitive patterns of overload.",
        display_order: 1,
        lessons: [
          {
            id: "50000000-0000-4000-8000-000000000501",
            slug: "welcome-and-how-to-use-this-programme",
            title: "Welcome and How to Use This Programme",
            content_type: "article",
            duration_seconds: 300,
            display_order: 1,
            is_preview: true,
          },
          {
            id: "50000000-0000-4000-8000-000000000502",
            slug: "mapping-your-weekly-stress-triggers",
            title: "Mapping Your Weekly Stress Triggers",
            content_type: "worksheet",
            duration_seconds: 600,
            display_order: 2,
            is_preview: false,
          },
        ],
      },
    ],
  },
  {
    id: "30000000-0000-4000-8000-000000000302",
    slug: "navigating-workplace-burnout-with-clarity",
    title: "Navigating Workplace Burnout with Clarity",
    summary:
      "Self-paced reflection modules and practical boundary frameworks for professionals managing chronic work fatigue.",
    description:
      "Explore structured exercises for setting sustainable work boundaries, communicating capacity, and rebuilding recovery habits.",
    pricing_type: "paid",
    price: "2500.00",
    currency: "KES",
    difficulty_level: "intermediate",
    publication_status: "published",
    published_at: "2026-11-12T08:00:00Z",
    creator: {
      profile_id: "10000000-0000-4000-8000-000000000102",
      professional_title: "David Ochieng — Counselling Psychologist",
      headline:
        "Supportive online counselling for relationships, grief, and workplace wellbeing.",
    },
    modules: [
      {
        id: "40000000-0000-4000-8000-000000000402",
        title: "Recognising Burnout Cycles",
        description: "Distinguishing short-term fatigue from sustained burnout.",
        display_order: 1,
        lessons: [
          {
            id: "50000000-0000-4000-8000-000000000503",
            slug: "overview-of-the-burnout-cycle",
            title: "Overview of the Burnout Cycle",
            content_type: "article",
            duration_seconds: 420,
            display_order: 1,
            is_preview: true,
          },
          {
            id: "50000000-0000-4000-8000-000000000504",
            slug: "sustainable-boundary-scripts",
            title: "Sustainable Boundary Scripts",
            content_type: "pdf",
            duration_seconds: 720,
            display_order: 2,
            is_preview: false,
          },
        ],
      },
    ],
  },
];

export const DEV_MOCK_ANNOUNCEMENTS: readonly ActiveAnnouncementDTO[] = [
  {
    id: "60000000-0000-4000-8000-000000000601",
    title: "Development Preview Mode",
    body: "Sample directory and learning programme data is shown via isolated dev-only fixtures.",
    announcement_type: "info",
    target_audience: "all",
    is_active: true,
    starts_at: "2026-12-01T00:00:00Z",
    ends_at: null,
    created_by_user_id: "00000000-0000-4000-8000-000000000001",
    created_at: "2026-12-01T00:00:00Z",
  },
];

export const DEV_MOCK_PUBLIC_FAQS: readonly PublicFaqItemDTO[] = [
  {
    id: "faq-general-1",
    category: "general",
    question: "What is PsychHub?",
    answer:
      "PsychHub brings together verified mental wellness professionals and self-paced learning programmes in one accessible platform.",
  },
  {
    id: "faq-account-1",
    category: "account-access",
    question: "Who can create a PsychHub account?",
    answer:
      "Adults aged 18+ and adolescents aged 13–17 under PsychHub safeguarding guidelines may register. Individuals under 13 are not eligible to register.",
  },
  {
    id: "faq-programmes-1",
    category: "learning-programmes",
    question: "Are learning programmes self-paced?",
    answer:
      "Yes. Published learning programmes are structured into modules and lessons that you can follow at your own pace once enrolled.",
  },
];

export function mockListPublicProfessionals(params?: {
  query?: string;
  min_price?: number;
  max_price?: number;
  page?: number;
  limit?: number;
}): PaginatedApiResult<PublicProfessionalItemDTO> {
  assertPublicShowcaseAllowed("GET /api/v1/public/professionals");

  const q = params?.query?.trim().toLowerCase() ?? "";
  const page = Math.max(1, params?.page ?? 1);
  const limit = Math.max(1, params?.limit ?? 10);

  const filtered = DEV_MOCK_PUBLIC_PROFESSIONALS.filter((item) => {
    if (q) {
      const hay = `${item.professional_title} ${item.headline ?? ""} ${item.bio} ${item.category_name ?? ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    const rate = Number(item.default_hourly_rate);
    if (params?.min_price !== undefined && rate < params.min_price) {
      return false;
    }
    if (params?.max_price !== undefined && rate > params.max_price) {
      return false;
    }
    return true;
  });

  const totalItems = filtered.length;
  const totalPages = totalItems > 0 ? Math.ceil(totalItems / limit) : 0;
  const offset = (page - 1) * limit;
  const items: PublicProfessionalItemDTO[] = filtered
    .slice(offset, offset + limit)
    .map(({ services: _services, ...summary }) => summary);

  return {
    items,
    pagination: {
      page,
      page_size: limit,
      total_items: totalItems,
      total_pages: totalPages,
      has_next: page < totalPages,
      has_prev: page > 1,
    },
    status: 200,
    correlationId: generateCorrelationId(),
    source: resolveShowcaseSource(),
  };
}

export function mockGetPublicProfessionalDetail(
  slugOrId: string,
): ApiResult<PublicProfessionalDetailDTO> | null {
  assertPublicShowcaseAllowed("GET /api/v1/public/professionals/{slug_or_id}");
  const needle = slugOrId.trim().toLowerCase();
  const match = DEV_MOCK_PUBLIC_PROFESSIONALS.find(
    (p) => p.id.toLowerCase() === needle || p.slug?.toLowerCase() === needle,
  );
  if (!match) {
    return null;
  }
  return {
    data: match,
    status: 200,
    correlationId: generateCorrelationId(),
    source: resolveShowcaseSource(),
  };
}

export function mockListPublicProgrammes(params?: {
  query?: string;
  pricing_type?: string;
  difficulty_level?: string;
  min_price?: number;
  max_price?: number;
  page?: number;
  limit?: number;
}): PaginatedApiResult<PublicProgrammeSummaryDTO> {
  assertPublicShowcaseAllowed("GET /api/v1/programmes");

  const q = params?.query?.trim().toLowerCase() ?? "";
  const page = Math.max(1, params?.page ?? 1);
  const limit = Math.max(1, params?.limit ?? 12);

  const filtered = DEV_MOCK_PUBLIC_PROGRAMMES.filter((prog) => {
    if (q) {
      const hay = `${prog.title} ${prog.summary ?? ""} ${prog.description ?? ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    if (
      params?.pricing_type &&
      prog.pricing_type.toLowerCase() !== params.pricing_type.trim().toLowerCase()
    ) {
      return false;
    }
    if (
      params?.difficulty_level &&
      (prog.difficulty_level ?? "").toLowerCase() !==
        params.difficulty_level.trim().toLowerCase()
    ) {
      return false;
    }
    const price = Number(prog.price);
    if (params?.min_price !== undefined && price < params.min_price) {
      return false;
    }
    if (params?.max_price !== undefined && price > params.max_price) {
      return false;
    }
    return true;
  });

  const totalItems = filtered.length;
  const totalPages = totalItems > 0 ? Math.ceil(totalItems / limit) : 0;
  const offset = (page - 1) * limit;
  const items: PublicProgrammeSummaryDTO[] = filtered
    .slice(offset, offset + limit)
    .map((prog) => ({
      id: prog.id,
      slug: prog.slug,
      title: prog.title,
      summary: prog.summary,
      pricing_type: prog.pricing_type,
      price: prog.price,
      currency: prog.currency,
      difficulty_level: prog.difficulty_level,
      publication_status: prog.publication_status,
      published_at: prog.published_at,
      modules_count: prog.modules.length,
      lessons_count: prog.modules.reduce((acc, m) => acc + m.lessons.length, 0),
      creator: prog.creator,
    }));

  return {
    items,
    pagination: {
      page,
      page_size: limit,
      total_items: totalItems,
      total_pages: totalPages,
      has_next: page < totalPages,
      has_prev: page > 1,
    },
    status: 200,
    correlationId: generateCorrelationId(),
    source: resolveShowcaseSource(),
  };
}

export function mockGetPublicProgrammeDetail(
  slug: string,
): ApiResult<PublicProgrammeDetailDTO> | null {
  assertPublicShowcaseAllowed("GET /api/v1/programmes/{slug}");
  const needle = slug.trim().toLowerCase();
  const match = DEV_MOCK_PUBLIC_PROGRAMMES.find(
    (p) => p.slug.toLowerCase() === needle || p.id.toLowerCase() === needle,
  );
  if (!match) {
    return null;
  }
  return {
    data: match,
    status: 200,
    correlationId: generateCorrelationId(),
    source: resolveShowcaseSource(),
  };
}

export function mockGetPublicProgrammeAccess(): ApiResult<PublicProgrammeAccessDTO> {
  assertPublicShowcaseAllowed("GET /api/v1/programmes/{slug}/access");
  return {
    data: {
      has_access: false,
      is_entitled: false,
      reason: "unauthenticated",
      enrolment_id: null,
      enrolment_status: null,
    },
    status: 200,
    correlationId: generateCorrelationId(),
    source: resolveShowcaseSource(),
  };
}

export function mockGetPublicLessonPreview(
  programmeSlug: string,
  lessonSlug: string,
): ApiResult<LessonPreviewDTO> | null {
  assertPublicShowcaseAllowed(
    "GET /api/v1/programmes/{slug}/lessons/{lesson_slug}/preview",
  );
  const prog = DEV_MOCK_PUBLIC_PROGRAMMES.find(
    (p) => p.slug.toLowerCase() === programmeSlug.trim().toLowerCase(),
  );
  if (!prog) return null;

  const isPreview = isPublicPreviewEnabled();
  for (const mod of prog.modules) {
    const lesson = mod.lessons.find(
      (l) => l.slug.toLowerCase() === lessonSlug.trim().toLowerCase(),
    );
    if (lesson && lesson.is_preview) {
      return {
        data: {
          id: lesson.id,
          module_id: mod.id,
          programme_slug: prog.slug,
          slug: lesson.slug,
          title: lesson.title,
          content_type: lesson.content_type,
          body_content: isPreview
            ? `Welcome to "${lesson.title}". In this guided preview module from ${prog.title}, you will explore practical strategies to notice early stress signals, pace daily commitments intentionally, and build simple grounding habits you can apply right away.`
            : "Sample preview lesson content for development UI verification.",
          media_stream_url: null,
          duration_seconds: lesson.duration_seconds ?? null,
          is_preview: true,
        },
        status: 200,
        correlationId: generateCorrelationId(),
        source: resolveShowcaseSource(),
      };
    }
  }
  return null;
}

export function mockListActiveAnnouncements(
  cohort = "all",
): ApiResult<ActiveAnnouncementDTO[]> {
  assertDevMockAllowed("GET /api/v1/administration/announcements/active");
  return {
    data: DEV_MOCK_ANNOUNCEMENTS.filter(
      (a) => a.target_audience === "all" || a.target_audience === cohort,
    ),
    status: 200,
    correlationId: generateCorrelationId(),
    source: "dev-mock",
  };
}

export function mockSubmitContactEnquiry(
  payload: ContactEnquiryRequest,
): ApiResult<ContactEnquiryResponseDTO> {
  assertPublicShowcaseAllowed("POST /api/v1/public/contact");
  const isPreview = isPublicPreviewEnabled();
  return {
    data: {
      reference_id: `${isPreview ? "PREV" : "DEV"}-ENQ-${generateCorrelationId().slice(0, 8).toUpperCase()}`,
      status: isPreview ? "preview_received" : "dev_mock_received",
      submitted_at: new Date().toISOString(),
      message: isPreview
        ? `Thank you — your enquiry "${payload.subject}" has been recorded in this standalone preview session.`
        : `Development-only mock acknowledgement for "${payload.subject}". Backend POST /api/v1/public/contact is not yet implemented.`,
    },
    status: 201,
    correlationId: generateCorrelationId(),
    source: resolveShowcaseSource(),
  };
}

export function mockListPublicFaqs(): ApiResult<PublicFaqItemDTO[]> {
  assertDevMockAllowed("GET /api/v1/public/faqs");
  return {
    data: [...DEV_MOCK_PUBLIC_FAQS],
    status: 200,
    correlationId: generateCorrelationId(),
    source: "dev-mock",
  };
}
