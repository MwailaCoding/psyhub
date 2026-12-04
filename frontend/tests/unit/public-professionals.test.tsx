import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ProfessionalsDirectoryView } from "@/features/public/professionals/ProfessionalsDirectoryView";
import { ProfessionalProfileView } from "@/features/public/professional-profile/ProfessionalProfileView";
import { ApiClientError } from "@/lib/api";
import {
  DEV_MOCK_PUBLIC_PROFESSIONALS,
  professionalsService,
} from "@/services";

const replaceMock = vi.fn();
let currentSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
  usePathname: () => "/professionals",
  useSearchParams: () => currentSearchParams,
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

describe("Public Professionals Pages (PUB-04, PUB-05)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    replaceMock.mockReset();
    currentSearchParams = new URLSearchParams();
  });

  it("PUB-04 renders explicit ErrorState with correlation ID on live 500 without faking success", async () => {
    vi.spyOn(professionalsService, "listPublic").mockRejectedValue(
      new ApiClientError({
        status: 500,
        errorCode: "INTERNAL_SERVER_ERROR",
        message: "Directory database unavailable.",
        correlationId: "corr-dir-500",
      }),
    );
    vi.spyOn(professionalsService, "listCategories").mockRejectedValue(
      new ApiClientError({
        status: 404,
        errorCode: "NOT_FOUND",
        message: "Not found",
        correlationId: "corr-cat-404",
      }),
    );

    render(<ProfessionalsDirectoryView />);

    await waitFor(() => {
      expect(
        screen.getByText(/Professional directory is temporarily unavailable/i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/corr-dir-500/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", {
        name: /Preview Sample Data \(Dev Only\)/i,
      }),
    ).not.toBeInTheDocument();

    // When explicit dev mock flag is enabled, the 1-click preview toggle becomes available
    const prevFlag = process.env.NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS;
    process.env.NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS = "true";
    try {
      fireEvent.click(screen.getByRole("button", { name: /Try Again/i }));
      const previewBtn = await screen.findByRole("button", {
        name: /Preview Sample Data \(Dev Only\)/i,
      });
      fireEvent.click(previewBtn);
      await waitFor(() => {
        expect(screen.getByText("Dr. Grace Mwangi")).toBeInTheDocument();
      });
      expect(
        screen.getByText(/Development preview data active/i),
      ).toBeInTheDocument();
    } finally {
      process.env.NEXT_PUBLIC_ENABLE_MOCK_FALLBACKS = prevFlag;
    }
  });

  it("PUB-04 renders isolated populated directory cards, keyword search, and honest unsupported filter notes", async () => {
    const listSpy = vi
      .spyOn(professionalsService, "listPublic")
      .mockResolvedValue({
        items: DEV_MOCK_PUBLIC_PROFESSIONALS.map(
          ({ services: _services, ...summary }) => summary,
        ),
        pagination: {
          page: 1,
          page_size: 10,
          total_items: DEV_MOCK_PUBLIC_PROFESSIONALS.length,
          total_pages: 1,
          has_next: false,
          has_prev: false,
        },
        status: 200,
        correlationId: "corr-dir-200",
        source: "live",
      });
    vi.spyOn(professionalsService, "listCategories").mockResolvedValue({
      data: [
        {
          id: "cat-1",
          slug: "clinical",
          name: "Clinical Psychology",
          description: "Clinical psychological practitioners",
        },
      ],
      status: 200,
      correlationId: "corr-cat-200",
      source: "live",
    });

    render(<ProfessionalsDirectoryView />);

    await waitFor(() => {
      expect(screen.getByText("Dr. Grace Mwangi")).toBeInTheDocument();
    });
    expect(
      screen.getByText(`${DEV_MOCK_PUBLIC_PROFESSIONALS.length} Professionals found`),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Location and service-type filters are pending backend API support/i),
    ).toBeInTheDocument();

    const input = screen.getByPlaceholderText(/Search by name, specialty or keyword/i);
    fireEvent.change(input, { target: { value: "Grace" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(listSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ query: "Grace", page: 1 }),
        expect.any(Object),
      );
    });
  });

  it("PUB-05 renders profile hero, service modal, auth transition CTA, and fixes typo", async () => {
    const mockProf = DEV_MOCK_PUBLIC_PROFESSIONALS[0];
    vi.spyOn(professionalsService, "getPublicDetail").mockResolvedValue({
      data: mockProf,
      status: 200,
      correlationId: "corr-prof-200",
      source: "live",
    });

    render(<ProfessionalProfileView slugOrId="dr-grace-mwangi" />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 1, name: "Dr. Grace Mwangi" }),
      ).toBeInTheDocument();
    });

    // Verify typo fix (CONFLICT-09)
    expect(
      screen.getByText(
        "Explore learning programmes created and facilitated by this professional.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/apnessional/i)).not.toBeInTheDocument();

    // Verify unauthenticated CTA routes via /login?next=...&serviceId=...
    const chooseLinks = screen.getAllByRole("link", {
      name: /Choose This Service/i,
    });
    expect(chooseLinks[0]).toHaveAttribute(
      "href",
      expect.stringContaining("/login?next="),
    );
    expect(chooseLinks[0]).toHaveAttribute(
      "href",
      expect.stringContaining("serviceId="),
    );

    // Verify Details modal opens cleanly
    const detailButtons = screen.getAllByRole("button", { name: "Details" });
    fireEvent.click(detailButtons[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Consultation service overview")).toBeInTheDocument();
  });

  it("PUB-05 renders calm unavailable state when practitioner returns 404", async () => {
    vi.spyOn(professionalsService, "getPublicDetail").mockRejectedValue(
      new ApiClientError({
        status: 404,
        errorCode: "NOT_FOUND",
        message: "Practitioner not found.",
        correlationId: "corr-prof-404",
      }),
    );

    render(<ProfessionalProfileView slugOrId="missing-practitioner" />);

    await waitFor(() => {
      expect(
        screen.getByText(
          /This professional profile is currently unavailable/i,
        ),
      ).toBeInTheDocument();
    });
  });
});
