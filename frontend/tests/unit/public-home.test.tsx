import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { HomePageView } from "@/features/public/home/HomePageView";

describe("PUB-01 Homepage", () => {
  it("renders all 6 content bands, primary CTAs, and interactive FAQ preview", () => {
    render(<HomePageView />);

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: /Your mental wellbeing deserves space\./i,
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "What is PsychHub?" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /A digital mental wellness platform that brings together professional support and practical learning, so you can learn, connect and thrive on your mental wellness journey\./i,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", {
        name: /Young woman seated peacefully in a sunlit living room holding a warm mug/i,
      }),
    ).toHaveAttribute("src", expect.stringContaining("hero-lifestyle.jpg"));
    expect(screen.getByText("Professional support.")).toBeInTheDocument();
    expect(screen.getByText("At your pace.")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "How PsychHub Works" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "A safe and trusted space" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Frequently Asked Questions" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Join PsychHub as a Professional" }),
    ).toBeInTheDocument();

    // Primary and professional onboarding links
    expect(
      screen.getAllByRole("link", { name: /Find a Professional/i })[0],
    ).toHaveAttribute("href", "/professionals");
    expect(
      screen.getAllByRole("link", { name: /Explore Programmes/i })[0],
    ).toHaveAttribute("href", "/programmes");
    expect(
      screen.getByRole("link", { name: /How PsychHub Works/i }),
    ).toHaveAttribute("href", "/how-it-works");
    expect(
      screen.getByRole("link", { name: /Apply to Join/i }),
    ).toHaveAttribute("href", "/register?intent=professional");

    // FAQ single-open accordion toggle
    const q1 = screen.getByRole("button", {
      name: /How do I find the right professional for me\?/i,
    });
    const q2 = screen.getByRole("button", {
      name: /Are the programmes self-paced\?/i,
    });
    expect(q1).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(q1);
    expect(q1).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(q2);
    expect(q1).toHaveAttribute("aria-expanded", "false");
    expect(q2).toHaveAttribute("aria-expanded", "true");
  });
});
