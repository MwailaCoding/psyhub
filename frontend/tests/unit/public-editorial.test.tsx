import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { PublicFooter, PublicHeader } from "@/components/public";
import { AboutPageView } from "@/features/public/about/AboutPageView";
import { ServicesPageView } from "@/features/public/services/ServicesPageView";
import { HowItWorksPageView } from "@/features/public/how-it-works/HowItWorksPageView";

vi.mock("next/navigation", () => ({
  usePathname: () => "/how-it-works",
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

describe("Public Editorial Pages (PUB-02, PUB-03, PUB-08)", () => {
  it("renders PUB-02 About sections, purpose banner, approach pillars, and safe copy", () => {
    render(<AboutPageView />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      /A little more about PsychHub\./i,
    );
    expect(
      screen.getByText(/Mental wellness support and learning, brought together\./i),
    ).toBeInTheDocument();
    expect(screen.getByText("Our Approach")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Explore Services/i })).toHaveAttribute(
      "href",
      "/services",
    );
    expect(screen.getByRole("link", { name: /Contact PsychHub/i })).toHaveAttribute(
      "href",
      "/contact",
    );
  });

  it("renders PUB-03 Services two pillars with matching header dropdown anchor IDs", () => {
    const { container } = render(<ServicesPageView />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      /Support and learning, in one place\./i,
    );
    expect(container.querySelector("#professional-support")).toBeInTheDocument();
    expect(container.querySelector("#learning-growth")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Explore Professionals/i }),
    ).toHaveAttribute("href", "/professionals");
    expect(
      screen.getByRole("link", { name: /Browse Programmes/i }),
    ).toHaveAttribute("href", "/programmes");

    // Interactive pathway filter tab switcher
    fireEvent.click(screen.getByRole("tab", { name: "Learning Programmes" }));
    expect(
      screen.queryByRole("heading", { level: 3, name: "Professional Services" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 3, name: "Learning Programmes" }),
    ).toBeInTheDocument();
  });

  it("renders PUB-08 How It Works minimalist pathways with canonical shell and age eligibility baseline", () => {
    render(
      <>
        <PublicHeader />
        <HowItWorksPageView />
        <PublicFooter />
      </>,
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      /Explore support and learning on PsychHub\./i,
    );
    expect(
      screen.getByRole("link", { name: /Browse Professionals/i }),
    ).toHaveAttribute("href", "/professionals");
    expect(
      screen.getByRole("link", { name: /Browse Programmes/i }),
    ).toHaveAttribute("href", "/programmes");
    // Age eligibility baseline (`CONFLICT-10`)
    expect(screen.getByText(/Age & eligibility baseline:/i)).toBeInTheDocument();
    expect(screen.getByText(/under 13 are ineligible/i)).toBeInTheDocument();
    // Canonical header/footer includes "How It Works"
    expect(screen.getAllByRole("link", { name: "How It Works" }).length).toBeGreaterThanOrEqual(2);
  });
});
