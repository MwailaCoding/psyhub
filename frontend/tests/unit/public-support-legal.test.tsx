import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { FaqsPageView } from "@/features/public/faqs/FaqsPageView";
import { ContactPageView } from "@/features/public/contact/ContactPageView";
import { PrivacyPageView } from "@/features/public/privacy/PrivacyPageView";
import { TermsPageView } from "@/features/public/terms/TermsPageView";
import { PortalAccessNoticeView } from "@/features/public/auth-preview/PortalAccessNoticeView";
import { PublicUnavailableState } from "@/components/public/PublicUnavailableState";
import { ApiClientError } from "@/lib/api";
import { publicService } from "@/services";

let mockSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  usePathname: () => "/faqs",
  useSearchParams: () => mockSearchParams,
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

describe("Public Support, Legal & 404 Pages (PUB-09 to PUB-13)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockSearchParams = new URLSearchParams();
  });

  it("PUB-09 supports global search across all categories and single-open FAQ accordion", () => {
    render(<FaqsPageView />);

    expect(
      screen.getByRole("heading", { level: 1, name: /Got questions\? We've got answers\./i }),
    ).toBeInTheDocument();

    // Global search finds Privacy Security & Account Access entries while on General tab
    const searchInput = screen.getByPlaceholderText(/Search all questions and answers/i);
    fireEvent.change(searchInput, { target: { value: "adolescents aged 13" } });

    expect(
      screen.getByText(/Who is eligible to register and use PsychHub\?/i),
    ).toBeInTheDocument();

    // Test single-open behavior across two FAQ items after resetting search
    fireEvent.change(searchInput, { target: { value: "" } });
    const q1 = screen.getByRole("button", { name: /What is PsychHub\?/i });
    const q2 = screen.getByRole("button", {
      name: /Is PsychHub an emergency or crisis response service\?/i,
    });
    expect(q1).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(q2);
    expect(q2).toHaveAttribute("aria-expanded", "true");
    expect(q1).toHaveAttribute("aria-expanded", "false");
  });

  it("PUB-10 validates required fields, shows live counter, and reports 404 honestly without faking success", async () => {
    vi.spyOn(publicService, "submitContactEnquiry").mockRejectedValue(
      new ApiClientError({
        status: 404,
        errorCode: "NOT_FOUND",
        message: "Not found",
        correlationId: "corr-contact-404",
      }),
    );

    render(<ContactPageView />);

    // Empty submit triggers validation errors
    fireEvent.click(screen.getByRole("button", { name: /Send Enquiry/i }));
    expect(screen.getByText("Full name is required.")).toBeInTheDocument();
    expect(screen.getByText("Message is required.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Full name/i), {
      target: { value: "Jane Doe" },
    });
    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "jane@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/Enquiry category/i), {
      target: { value: "general" },
    });
    fireEvent.change(screen.getByLabelText(/Subject/i), {
      target: { value: "Platform question" },
    });
    fireEvent.change(screen.getByLabelText(/Message/i), {
      target: { value: "Hello PsychHub team." },
    });

    expect(screen.getByText("20 / 1,000")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Send Enquiry/i }));

    await waitFor(() => {
      expect(
        screen.getAllByText(/Public enquiry submission is currently unavailable/i).length,
      ).toBeGreaterThan(0);
    });
    expect(screen.getByText(/corr-contact-404/i)).toBeInTheDocument();
    expect(screen.queryByText(/Enquiry received/i)).not.toBeInTheDocument();
  });

  it("PUB-11 handles 401 cleanly and renders all 10 sections without internal baseline wording or PDF downloads", async () => {
    vi.spyOn(publicService, "getActivePrivacyNotice").mockResolvedValue({
      data: {
        available: false,
        requiresAuth: true,
        notice: null,
        statusCode: 401,
        errorCode: "UNAUTHORIZED",
        message: "Auth required",
        correlationId: "corr-privacy-401",
      },
      status: 401,
      correlationId: "corr-privacy-401",
      source: "live",
    });

    render(<PrivacyPageView />);

    await waitFor(() => {
      expect(screen.getByText(/Published for public reading/i)).toBeInTheDocument();
    });
    expect(screen.queryByText(/v0\.1 planning baseline/i)).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /10\. Privacy Contact & Updates/i })).toBeInTheDocument();
    expect(screen.queryByText(/Download PDF/i)).not.toBeInTheDocument();
  });

  it("PUB-12 renders all 16 Terms & Policies sections without internal draft wording", () => {
    render(<TermsPageView />);

    expect(
      screen.getByRole("heading", { level: 1, name: /Terms & Policies/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /16\. Contact & Legal Information/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Enrolling in a programme does not create a clinical relationship/i),
    ).toBeInTheDocument();
    expect(screen.queryByText(/v0\.1/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Download PDF/i)).not.toBeInTheDocument();
  });

  it("PUB-13 renders 404 recovery actions Return Home and Contact PsychHub", () => {
    render(<PublicUnavailableState scenario="not-found" />);

    expect(
      screen.getByRole("heading", { level: 1, name: /We couldn.t find that page\./i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Return Home/i })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: /Contact PsychHub/i })).toHaveAttribute(
      "href",
      "/contact",
    );
  });

  it("Pre-portal /login and /register gateway handles intent query cleanly without faking auth", () => {
    mockSearchParams = new URLSearchParams("intent=professional");
    render(<PortalAccessNoticeView mode="register" />);
    expect(
      screen.getByRole("heading", { level: 1, name: /Practitioner onboarding is opening soon\./i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Contact PsychHub/i })).toHaveAttribute(
      "href",
      "/contact",
    );
  });
});
