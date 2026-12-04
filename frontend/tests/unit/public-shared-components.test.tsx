import React from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  PublicAccentPhrase,
  PublicAccordion,
  PublicArtwork,
  PublicBreadcrumbBar,
  PublicCtaBanner,
  PublicFilterSidebar,
  PublicFooter,
  PublicHeader,
  PublicHero,
  PublicListSkeleton,
  PublicMobileFilterDrawer,
  PublicPageShell,
  PublicPillLink,
  PublicPortraitAvatar,
  PublicSearchBar,
  PublicSection,
  PublicStateBanner,
  PublicStickyToc,
  PublicUnavailableState,
  extractInitials,
} from "@/components/public";
import PublicShellLayout from "@/app/(public)/layout";

describe("PH-FE-002 Public Shared Shell & Components", () => {
  it("renders minimalist 4-item PublicHeader with BrandLogo >=240px, auth CTAs, and active Services highlight on /how-it-works", () => {
    render(<PublicHeader currentPath="/how-it-works" />);

    const logo = screen.getByRole("img", { name: /PsychHub/i });
    expect(logo).toHaveAttribute("width", "240");
    expect(logo.style.aspectRatio).toBe("800 / 264");
    expect(logo).toHaveAttribute(
      "src",
      "/brand/logos/psychhub-logo-horizontal-full-colour-800w.png",
    );

    const nav = screen.getByRole("navigation", { name: "Primary navigation" });
    expect(
      within(nav).getByRole("link", { name: "Professionals" }),
    ).toHaveAttribute("href", "/professionals");
    expect(within(nav).getByRole("link", { name: "Programmes" })).toHaveAttribute(
      "href",
      "/programmes",
    );

    const servicesButton = within(nav).getByRole("button", { name: /Services/i });
    expect(servicesButton.className).toContain("--ph-color-soft-gold");
    expect(servicesButton.className).toContain("--ph-color-midnight-navy");

    expect(within(nav).getByRole("button", { name: /Support/i })).toBeInTheDocument();

    expect(screen.getByRole("link", { name: "Sign In" })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: "Get Started" })).toHaveAttribute(
      "href",
      "/register",
    );
  });

  it("supports keyboard-accessible Services and Support dropdowns with Escape and outside-click dismissal", () => {
    render(
      <div>
        <PublicHeader currentPath="/services" />
        <button type="button">Outside Target</button>
      </div>,
    );

    const trigger = screen.getByRole("button", { name: /Services/i });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(trigger).toHaveAttribute("aria-haspopup", "menu");

    fireEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");

    const menu = screen.getByRole("menu", { name: "Services submenu" });
    const overview = within(menu).getByRole("menuitem", {
      name: /Services Overview/i,
    });
    const care = within(menu).getByRole("menuitem", {
      name: /One-to-One Care/i,
    });
    const learning = within(menu).getByRole("menuitem", {
      name: /Self-Guided Programmes/i,
    });
    const howItWorks = within(menu).getByRole("menuitem", {
      name: /How It Works/i,
    });

    expect(overview).toHaveAttribute("href", "/services");
    expect(care).toHaveAttribute("href", "/services#professional-support");
    expect(learning).toHaveAttribute("href", "/services#learning-growth");
    expect(howItWorks).toHaveAttribute("href", "/how-it-works");

    fireEvent.keyDown(overview, { key: "ArrowDown" });
    expect(document.activeElement).toBe(care);

    fireEvent.keyDown(window, { key: "Escape" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(document.activeElement).toBe(trigger);

    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    expect(trigger).toHaveAttribute("aria-expanded", "true");

    fireEvent.mouseDown(screen.getByRole("button", { name: "Outside Target" }));
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    // Verify Support dropdown opens cleanly
    const supportTrigger = screen.getByRole("button", { name: /Support/i });
    fireEvent.click(supportTrigger);
    const supportMenu = screen.getByRole("menu", { name: "Support submenu" });
    expect(within(supportMenu).getByRole("menuitem", { name: /Contact Us/i })).toHaveAttribute(
      "href",
      "/contact",
    );
  });

  it("opens and closes PublicMobileNav with expandable Services and Support sub-links", () => {
    render(<PublicHeader currentPath="/professionals" />);

    const openBtn = screen.getByRole("button", { name: "Open navigation menu" });
    fireEvent.click(openBtn);

    const dialog = screen.getByRole("dialog", { name: "Public website navigation" });
    expect(dialog).toBeInTheDocument();

    const servicesToggle = within(dialog).getByRole("button", { name: /Services/i });
    fireEvent.click(servicesToggle);
    expect(
      within(dialog).getByRole("link", { name: /One-to-One Care/i }),
    ).toHaveAttribute("href", "/services#professional-support");

    fireEvent.keyDown(window, { key: "Escape" });
    expect(
      screen.queryByRole("dialog", { name: "Public website navigation" }),
    ).not.toBeInTheDocument();
  });

  it("renders PublicFooter with monochrome white logo, 4 columns, zero social icons, and 2026 copyright", () => {
    render(<PublicFooter currentPath="/privacy" />);

    const logo = screen.getByRole("img", { name: /PsychHub/i });
    expect(logo).toHaveAttribute(
      "src",
      "/brand/logos/psychhub-logo-horizontal-white.png",
    );
    expect(
      screen.getByText("Mental wellness support and learning, in one place."),
    ).toBeInTheDocument();

    expect(screen.getByRole("heading", { name: "Explore" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Platform" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Support" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Legal" })).toBeInTheDocument();

    expect(screen.queryByText("Help Centre")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/LinkedIn|Instagram|YouTube/i)).not.toBeInTheDocument();

    const privacyLink = screen.getByRole("link", { name: "Privacy Notice" });
    expect(privacyLink).toHaveAttribute("href", "/privacy");
    expect(privacyLink).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Terms & Policies" })).toHaveAttribute(
      "href",
      "/terms",
    );
    expect(screen.getByText(/© 2026 PsychHub\. All rights reserved\./)).toBeInTheDocument();
  });

  it("mounts PublicShellLayout with skip-to-content link, header, main#main-content, and footer", () => {
    render(
      <PublicShellLayout>
        <section>Public Body Content</section>
      </PublicShellLayout>,
    );

    const skipLink = screen.getByRole("link", { name: "Skip to main content" });
    expect(skipLink).toHaveAttribute("href", "#main-content");
    const main = screen.getByRole("main");
    expect(main).toHaveAttribute("id", "main-content");
    expect(main).toHaveTextContent("Public Body Content");
  });

  it("renders PublicSection surfaces, PublicHero with WCAG-safe PublicAccentPhrase, PublicBreadcrumbBar, and PublicCtaBanner", () => {
    render(
      <PublicPageShell>
        <PublicBreadcrumbBar
          items={[{ label: "Home", href: "/" }, { label: "Programmes" }]}
        />
        <PublicSection surface="gold-tint" data-testid="gold-section">
          <PublicHero
            eyebrow="LEARN • CONNECT • THRIVE"
            titleLevel="display"
            title={
              <>
                Your mental wellbeing{" "}
                <PublicAccentPhrase>deserves space.</PublicAccentPhrase>
              </>
            }
            description="Discover support and learning."
            tagline="Learn • Connect • Thrive"
            actions={
              <PublicPillLink href="/professionals" variant="navy">
                Find a Professional
              </PublicPillLink>
            }
            artwork={<PublicArtwork variant="hero-profile" />}
          />
        </PublicSection>
        <PublicCtaBanner
          variant="navy"
          title="Join PsychHub as a Professional"
          description="Expand your reach."
          actions={
            <PublicPillLink href="/register?intent=professional" variant="gold-on-navy">
              Apply to Join
            </PublicPillLink>
          }
        />
      </PublicPageShell>,
    );

    expect(screen.getByTestId("gold-section")).toHaveAttribute(
      "data-surface",
      "gold-tint",
    );
    expect(
      screen.getByRole("navigation", { name: "Breadcrumb" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 1, name: /Your mental wellbeing deserves space\./i }),
    ).toBeInTheDocument();
    const accent = screen.getByText("deserves space.").parentElement;
    expect(accent?.className).toContain("--ph-color-slate-blue");
    expect(screen.getByRole("link", { name: "Apply to Join" })).toHaveAttribute(
      "href",
      "/register?intent=professional",
    );
  });

  it("supports PublicSearchBar submission and clearing", () => {
    const onSubmit = vi.fn();
    const onClear = vi.fn();

    render(
      <PublicSearchBar
        label="Search professionals"
        placeholder="Search by name"
        buttonLabel="Search"
        onSubmit={onSubmit}
        onClear={onClear}
      />,
    );

    const input = screen.getByRole("searchbox", { name: "Search professionals" });
    fireEvent.change(input, { target: { value: "  anxiety  " } });
    fireEvent.submit(input.closest("form")!);
    expect(onSubmit).toHaveBeenCalledWith("anxiety");

    const clearBtn = screen.getByRole("button", { name: "Clear search" });
    fireEvent.click(clearBtn);
    expect(onClear).toHaveBeenCalledTimes(1);
    expect(input).toHaveValue("");
  });

  it("renders PublicFilterSidebar and PublicMobileFilterDrawer with Show more, unavailable notes, and actions", () => {
    const onToggle = vi.fn();
    const onRadioChange = vi.fn();
    const onSelectChange = vi.fn();
    const onClearAll = vi.fn();
    const onApply = vi.fn();

    const groups = [
      {
        id: "specialty",
        title: "Specialty",
        type: "checkbox" as const,
        initialVisibleCount: 2,
        selectedValues: ["counselling"],
        onToggle,
        options: [
          { value: "counselling", label: "Counselling", count: 18 },
          { value: "psychology", label: "Clinical Psychology", count: 12 },
          { value: "psychiatry", label: "Psychiatry", count: 6 },
        ],
      },
      {
        id: "price",
        title: "Price",
        type: "radio" as const,
        name: "pricing_type",
        value: "all",
        onChange: onRadioChange,
        options: [
          { value: "all", label: "All Programmes" },
          { value: "free", label: "Free Programmes" },
        ],
      },
      {
        id: "location",
        title: "Location",
        type: "select" as const,
        value: "",
        disabled: true,
        unavailableNote: "Backend location filtering is not yet supported.",
        onChange: onSelectChange,
        options: [{ value: "", label: "All Locations" }],
      },
    ];

    render(
      <div>
        <PublicFilterSidebar
          title="Filter Professionals"
          groups={groups}
          onClearAll={onClearAll}
          onApply={onApply}
        />
        <PublicMobileFilterDrawer
          title="Filter Professionals"
          activeCount={1}
          groups={groups}
          onClearAll={onClearAll}
          onApply={onApply}
        />
      </div>,
    );

    expect(screen.queryByLabelText(/Psychiatry/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show more" }));
    expect(screen.getByLabelText(/Psychiatry/i)).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText(/Clinical Psychology/i));
    expect(onToggle).toHaveBeenCalledWith("psychology");

    expect(
      screen.getByText("Backend location filtering is not yet supported."),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Apply Filters" }));
    expect(onApply).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /Filters\s*1/i }));
    const drawer = screen.getByRole("dialog", { name: "Filter Professionals" });
    expect(drawer).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(
      screen.queryByRole("dialog", { name: "Filter Professionals" }),
    ).not.toBeInTheDocument();
  });

  it("enforces single-open mode and multiple-open + Expand All in PublicAccordion", () => {
    const items = [
      { id: "q1", title: "Question 1", content: "Answer 1" },
      { id: "q2", title: "Question 2", content: "Answer 2" },
    ];

    const { rerender } = render(<PublicAccordion mode="single" items={items} />);

    const q1 = screen.getByRole("button", { name: "Question 1" });
    const q2 = screen.getByRole("button", { name: "Question 2" });

    fireEvent.click(q1);
    expect(q1).toHaveAttribute("aria-expanded", "true");
    expect(q2).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(q2);
    expect(q1).toHaveAttribute("aria-expanded", "false");
    expect(q2).toHaveAttribute("aria-expanded", "true");

    rerender(
      <PublicAccordion
        key="multi"
        mode="multiple"
        showExpandAll
        items={items}
      />,
    );

    const toggleAll = screen.getByRole("button", { name: "Expand All" });
    fireEvent.click(toggleAll);
    expect(screen.getByRole("button", { name: "Collapse All" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Question 1" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(screen.getByRole("button", { name: "Question 2" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });

  it("renders PublicStickyToc with desktop anchors and mobile jump select", () => {
    const onSelect = vi.fn();
    render(
      <PublicStickyToc
        items={[
          { id: "section-1", label: "1. Introduction" },
          { id: "section-2", label: "2. Information We Handle" },
        ]}
        activeId="section-1"
        onSelect={onSelect}
      />,
    );

    expect(
      screen.getByRole("link", { name: "1. Introduction" }),
    ).toHaveAttribute("aria-current", "location");

    const select = screen.getByRole("combobox", { name: "On this page" });
    fireEvent.change(select, { target: { value: "section-2" } });
    expect(onSelect).toHaveBeenCalledWith("section-2");
  });

  it("renders PublicPortraitAvatar with avatarUrl or accessible initials fallback", () => {
    expect(extractInitials("Dr. Grace Wanjiku")).toBe("GW");

    const { rerender } = render(
      <PublicPortraitAvatar name="Dr. Grace Wanjiku" avatarUrl={null} />,
    );
    expect(
      screen.getByRole("img", { name: "Dr. Grace Wanjiku initials avatar" }),
    ).toHaveTextContent("GW");

    rerender(
      <PublicPortraitAvatar
        name="James Otieno"
        avatarUrl="https://cdn.example.com/james.jpg"
      />,
    );
    const img = screen.getByRole("img", { name: "James Otieno" });
    expect(img).toHaveAttribute("src", "https://cdn.example.com/james.jpg");

    fireEvent.error(img);
    expect(
      screen.getByRole("img", { name: "James Otieno initials avatar" }),
    ).toHaveTextContent("JO");
  });

  it("renders PublicArtwork SVG variants deterministically with brand palette CSS vars", () => {
    const { container } = render(
      <div>
        <PublicArtwork variant="hero-profile" />
        <PublicArtwork variant="leaf-cluster" framed />
        <PublicArtwork variant="corner-wave" tone="gold" />
        <PublicArtwork variant="signpost-404" />
        <PublicArtwork variant="programme-cover" coverSeed="resilience-101" />
      </div>,
    );

    const svgs = container.querySelectorAll("svg");
    expect(svgs).toHaveLength(5);
    expect(
      container.querySelector('[data-artwork-variant="programme-cover"]'),
    ).toHaveAttribute("data-cover-theme");
  });

  it("renders PublicUnavailableState, PublicStateBanner (with correlationId), and PublicListSkeleton", () => {
    const onRetry = vi.fn();

    render(
      <div>
        <PublicUnavailableState scenario="service-unavailable" onRetry={onRetry} />
        <PublicStateBanner
          status="error"
          message="Directory temporarily unavailable."
          errorCode="INTERNAL_SERVER_ERROR"
          correlationId="corr-12345"
          onRetry={onRetry}
        />
        <PublicStateBanner
          status="empty"
          title="No professionals match"
          message="Try clearing your filters."
        />
        <PublicListSkeleton layout="grid" count={2} />
      </div>,
    );

    expect(
      screen.getByRole("heading", { level: 1, name: /This page is temporarily unavailable\./i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Return Home" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Contact PsychHub" })).toHaveAttribute(
      "href",
      "/contact",
    );

    expect(screen.getByText("INTERNAL_SERVER_ERROR")).toBeInTheDocument();
    expect(screen.getByText("corr-12345")).toBeInTheDocument();
    expect(screen.getByText("No professionals match")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Try Again" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
