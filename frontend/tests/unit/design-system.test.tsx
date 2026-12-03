import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  Alert,
  Badge,
  BrandLogo,
  Breadcrumbs,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Checkbox,
  Container,
  EmptyState,
  ErrorState,
  FormField,
  Grid,
  Heading,
  Input,
  LoadingState,
  Modal,
  NavLink,
  Pagination,
  RadioGroup,
  Select,
  Skeleton,
  Spinner,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tabs,
  Text,
  Textarea,
} from "@/components";

describe("Design System Primitives", () => {
  it("enforces BrandLogo surface polarity, >=240px min width, and 1344/443 aspect ratio", () => {
    const { rerender } = render(<BrandLogo surface="navy" width={120} />);
    const darkImg = screen.getByRole("img");
    expect(darkImg).toHaveAttribute(
      "src",
      "/brand/logos/psychhub-logo-horizontal-white.png",
    );
    expect(darkImg).toHaveAttribute("width", "240");
    expect(darkImg.style.aspectRatio).toBe("1344 / 443");

    rerender(<BrandLogo surface="pearl" variant="full-colour-800w" width={280} />);
    const lightImg = screen.getByRole("img");
    expect(lightImg).toHaveAttribute(
      "src",
      "/brand/logos/psychhub-logo-horizontal-full-colour-800w.png",
    );
    expect(lightImg).toHaveAttribute("width", "280");
  });

  it("renders Typography, Layout, Cards, Badges, and Alerts", () => {
    render(
      <Container>
        <Stack gap="4">
          <Heading level="h1">Manrope Heading</Heading>
          <Text variant="body">Inter body paragraph</Text>
          <Grid cols={2}>
            <Card surface="pearl">
              <CardHeader>
                <CardTitle>Pearl Card</CardTitle>
              </CardHeader>
              <CardContent>
                <Badge variant="gold-accent">Accent Tag</Badge>
              </CardContent>
            </Card>
            <Alert variant="success" title="Saved">
              Changes persisted.
            </Alert>
          </Grid>
        </Stack>
      </Container>,
    );

    expect(screen.getByRole("heading", { name: "Manrope Heading" })).toBeInTheDocument();
    expect(screen.getByText("Inter body paragraph")).toBeInTheDocument();
    expect(screen.getByText("Accent Tag")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Saved");
  });

  it("renders Buttons and accessible Form Controls", () => {
    const onClick = vi.fn();
    render(
      <div>
        <Button onClick={onClick}>Submit Form</Button>
        <FormField label="Email" required error="Invalid email">
          {({ id, describedBy, hasError }) => (
            <Input id={id} aria-describedby={describedBy} hasError={hasError} />
          )}
        </FormField>
        <Textarea aria-label="Notes" />
        <Select
          aria-label="Category"
          options={[{ value: "a", label: "Option A" }]}
        />
        <Checkbox label="Accept terms" />
        <RadioGroup
          name="mode"
          options={[
            { value: "one", label: "One" },
            { value: "two", label: "Two" },
          ]}
        />
      </div>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Submit Form" }));
    expect(onClick).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("textbox", { name: /Email/i })).toHaveAttribute(
      "aria-invalid",
      "true",
    );
  });

  it("renders Navigation, Tabs, Pagination, Table, Modal, Loading, Empty, and Error states", () => {
    const onClose = vi.fn();
    const onPageChange = vi.fn();
    const onRetry = vi.fn();

    render(
      <div>
        <Breadcrumbs items={[{ label: "Home", href: "/" }, { label: "Current" }]} />
        <NavLink href="/test" active>
          Active Link
        </NavLink>
        <Tabs
          items={[
            { id: "t1", label: "Tab One", content: <div>Content One</div> },
            { id: "t2", label: "Tab Two", content: <div>Content Two</div> },
          ]}
        />
        <Pagination
          page={1}
          totalPages={2}
          hasNext
          hasPrev={false}
          onPageChange={onPageChange}
        />
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Col</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow>
              <TableCell>Cell</TableCell>
            </TableRow>
          </TableBody>
        </Table>
        <Modal open title="Confirm Action" onClose={onClose}>
          Modal Body
        </Modal>
        <Spinner />
        <Skeleton className="h-4 w-20" />
        <LoadingState message="Fetching..." />
        <EmptyState title="Nothing here" description="No items found." />
        <ErrorState
          message="Network timeout"
          errorCode="REQUEST_TIMEOUT"
          correlationId="cid-99"
          onRetry={onRetry}
        />
      </div>,
    );

    fireEvent.click(screen.getByRole("tab", { name: "Tab Two" }));
    expect(screen.getByText("Content Two")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onPageChange).toHaveBeenCalledWith(2);

    expect(screen.getByRole("dialog")).toHaveTextContent("Modal Body");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
    expect(screen.getByText("cid-99")).toBeInTheDocument();
  });
});
