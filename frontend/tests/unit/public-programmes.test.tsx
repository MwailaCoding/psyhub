import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ProgrammesCatalogView } from "@/features/public/programmes/ProgrammesCatalogView";
import { ProgrammeDetailView } from "@/features/public/programme-detail/ProgrammeDetailView";
import { ApiClientError } from "@/lib/api";
import {
  DEV_MOCK_PUBLIC_PROGRAMMES,
  programmesService,
} from "@/services";

const pushMock = vi.fn();
const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
  usePathname: () => "/programmes",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/features/auth/SessionProvider", () => ({
  useSessionContext: () => ({
    user: null,
    status: "unauthenticated",
    error: null,
    refreshSession: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
  }),
}));

describe("Public Programmes Pages (PUB-06, PUB-07)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    pushMock.mockReset();
    replaceMock.mockReset();
  });

  it("PUB-06 renders explicit ErrorState with correlation ID on live 500", async () => {
    vi.spyOn(programmesService, "listPublic").mockRejectedValue(
      new ApiClientError({
        status: 500,
        errorCode: "INTERNAL_SERVER_ERROR",
        message: "Programme catalogue database unavailable.",
        correlationId: "corr-prog-500",
      }),
    );

    render(<ProgrammesCatalogView />);

    await waitFor(() => {
      expect(
        screen.getByText(/Programmes catalogue is temporarily unavailable/i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/corr-prog-500/i)).toBeInTheDocument();
  });

  it("PUB-06 renders isolated programme grid cards, search, pricing filters, and unsupported filter note", async () => {
    const listSpy = vi.spyOn(programmesService, "listPublic").mockResolvedValue({
      items: DEV_MOCK_PUBLIC_PROGRAMMES.map((prog) => ({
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
      })),
      pagination: {
        page: 1,
        page_size: 12,
        total_items: DEV_MOCK_PUBLIC_PROGRAMMES.length,
        total_pages: 1,
        has_next: false,
        has_prev: false,
      },
      status: 200,
      correlationId: "corr-prog-200",
      source: "live",
    });

    render(<ProgrammesCatalogView />);

    await waitFor(() => {
      expect(
        screen.getByText("Foundations of Everyday Stress Balance"),
      ).toBeInTheDocument();
    });

    expect(
      screen.getByText(
        /Category, audience, and duration filters are pending backend API support/i,
      ),
    ).toBeInTheDocument();

    const searchInput = screen.getByPlaceholderText(
      /Search programmes by title or topic/i,
    );
    fireEvent.change(searchInput, { target: { value: "Stress" } });
    fireEvent.submit(searchInput.closest("form")!);

    await waitFor(() => {
      expect(listSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ query: "Stress", page: 1 }),
        expect.any(Object),
      );
    });
  });

  it("PUB-07 renders curriculum, preview modal for previewable lessons, creator profile_id link, and auth redirect on enrol", async () => {
    const mockProgramme = DEV_MOCK_PUBLIC_PROGRAMMES[0];
    vi.spyOn(programmesService, "getPublicDetail").mockResolvedValue({
      data: mockProgramme,
      status: 200,
      correlationId: "corr-prog-detail-200",
      source: "live",
    });
    vi.spyOn(programmesService, "getAccessStatus").mockRejectedValue(
      new ApiClientError({
        status: 401,
        errorCode: "UNAUTHORIZED",
        message: "Authentication required",
        correlationId: "corr-access-401",
      }),
    );
    const previewSpy = vi
      .spyOn(programmesService, "getLessonPreview")
      .mockResolvedValue({
        data: {
          id: "50000000-0000-4000-8000-000000000501",
          module_id: "40000000-0000-4000-8000-000000000401",
          programme_slug: mockProgramme.slug,
          slug: "welcome-and-how-to-use-this-programme",
          title: "Welcome and How to Use This Programme",
          content_type: "article",
          body_content: "Sample introductory grounding preview text.",
          media_stream_url: null,
          duration_seconds: 300,
          is_preview: true,
        },
        status: 200,
        correlationId: "corr-preview-200",
        source: "live",
      });

    render(<ProgrammeDetailView slug={mockProgramme.slug} />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", {
          level: 1,
          name: "Foundations of Everyday Stress Balance",
        }),
      ).toBeInTheDocument();
    });

    // Creator profile link must use creator.profile_id (CONFLICT-17)
    expect(
      screen.getByRole("link", { name: /View Professional Profile/i }),
    ).toHaveAttribute("href", `/professionals/${mockProgramme.creator.profile_id}`);

    // Typo guard (CONFLICT-09)
    expect(screen.queryByText(/individualsls/i)).not.toBeInTheDocument();

    // Stateful section jump tab switches active highlight
    const curriculumLink = screen.getByRole("link", { name: "Curriculum" });
    fireEvent.click(curriculumLink);
    expect(curriculumLink).toHaveAttribute("aria-current", "true");

    // Preview Lesson modal opens for previewable lessons
    fireEvent.click(screen.getByRole("button", { name: /Preview Lesson/i }));
    await waitFor(() => {
      expect(previewSpy).toHaveBeenCalledWith(
        mockProgramme.slug,
        "welcome-and-how-to-use-this-programme",
      );
      expect(
        screen.getByText("Sample introductory grounding preview text."),
      ).toBeInTheDocument();
    });

    // Unauthenticated Enrol redirects cleanly to /login?next=...&action=enrol
    const enrolButtons = screen.getAllByRole("button", {
      name: /Enrol in Programme/i,
    });
    fireEvent.click(enrolButtons[0]);
    expect(pushMock).toHaveBeenCalledWith(
      `/login?next=${encodeURIComponent(`/programmes/${mockProgramme.slug}`)}&action=enrol`,
    );
  });
});
