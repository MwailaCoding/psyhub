"use client";

import React, { useState } from "react";
import { ShieldCheck, Sparkles } from "lucide-react";
import { Grid } from "@/components/layout/Grid";
import { Stack } from "@/components/layout/Stack";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Breadcrumbs } from "@/components/ui/Breadcrumbs";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Checkbox } from "@/components/ui/Checkbox";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { LoadingState, Skeleton, Spinner } from "@/components/ui/Loading";
import { Modal } from "@/components/ui/Modal";
import { NavLink } from "@/components/ui/NavLink";
import { Pagination } from "@/components/ui/Pagination";
import { RadioGroup } from "@/components/ui/RadioGroup";
import { Select } from "@/components/ui/Select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/Table";
import { Tabs } from "@/components/ui/Tabs";
import { Textarea } from "@/components/ui/Textarea";
import { Text } from "@/components/ui/Typography";

export function ComponentShowcase() {
  const [modalOpen, setModalOpen] = useState(false);
  const [alertVisible, setAlertVisible] = useState(true);
  const [page, setPage] = useState(1);
  const [roleChoice, setRoleChoice] = useState("client");
  const [consentChecked, setConsentChecked] = useState(true);

  return (
    <Stack gap="6">
      <Card surface="white" padding="lg">
        <CardHeader>
          <CardTitle>Buttons &amp; Badges</CardTitle>
          <CardDescription>
            Primary Navy, Secondary Slate, Outline, Ghost, and Destructive actions plus semantic status badges.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Stack gap="4">
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="primary" leftIcon={<Sparkles className="h-4 w-4" />}>
                Primary Action
              </Button>
              <Button variant="secondary">Secondary Action</Button>
              <Button variant="outline">Outline</Button>
              <Button variant="ghost">Ghost</Button>
              <Button variant="destructive">Destructive</Button>
              <Button variant="primary" loading>
                Loading
              </Button>
              <Button variant="outline" disabled>
                Disabled
              </Button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="navy">Midnight Navy</Badge>
              <Badge variant="slate">Slate Blue</Badge>
              <Badge variant="gold-accent">Gold Accent</Badge>
              <Badge variant="neutral">Neutral</Badge>
              <Badge variant="success">Verified</Badge>
              <Badge variant="warning">Pending Review</Badge>
              <Badge variant="error">Action Required</Badge>
              <Badge variant="info">Staging Ready</Badge>
            </div>
          </Stack>
        </CardContent>
      </Card>

      <Card surface="white" padding="lg">
        <CardHeader>
          <CardTitle>Accessible Form Controls (WCAG 2.2 SC 1.4.11 Borders &ge; 3.0:1)</CardTitle>
          <CardDescription>
            Inputs, selects, textareas, checkboxes, and radio groups using accessible border contrast.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Grid cols={2} gap="5">
            <FormField
              label="Full Name"
              required
              hint="Enter your legal or preferred display name."
            >
              {({ id, describedBy, hasError }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  hasError={hasError}
                  placeholder="Dr. Amina Ochieng"
                />
              )}
            </FormField>

            <FormField
              label="Email Address"
              required
              error="Please enter a valid institutional or personal email."
            >
              {({ id, describedBy, hasError }) => (
                <Input
                  id={id}
                  type="email"
                  aria-describedby={describedBy}
                  hasError={hasError}
                  defaultValue="invalid-email"
                />
              )}
            </FormField>

            <FormField label="Practice Category">
              {({ id }) => (
                <Select
                  id={id}
                  defaultValue="clinical"
                  options={[
                    { value: "clinical", label: "Clinical Psychologist" },
                    { value: "counselling", label: "Counselling Psychologist" },
                    { value: "family", label: "Marriage & Family Therapist" },
                  ]}
                />
              )}
            </FormField>

            <RadioGroup
              name="foundation-role-demo"
              legend="Account Intent"
              orientation="horizontal"
              value={roleChoice}
              onChange={setRoleChoice}
              options={[
                { value: "client", label: "Client / Learner" },
                { value: "professional", label: "Practitioner" },
              ]}
            />
          </Grid>

          <div className="mt-5 space-y-4">
            <FormField label="Professional Summary">
              {({ id }) => (
                <Textarea
                  id={id}
                  rows={3}
                  placeholder="Describe areas of psychological support..."
                />
              )}
            </FormField>
            <Checkbox
              label="I acknowledge the PsychHub privacy notice and data governance terms."
              description="Explicit informed consent is versioned in PostgreSQL."
              checked={consentChecked}
              onChange={(e) => setConsentChecked(e.target.checked)}
            />
          </div>
        </CardContent>
      </Card>

      <Card surface="white" padding="lg">
        <CardHeader>
          <CardTitle>Navigation, Modals, Alerts &amp; Data Table</CardTitle>
          <CardDescription>
            Reusable structural primitives ready for PH-FE-002 and portal phases.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Stack gap="5">
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-[var(--ph-radius-md)] border border-[var(--ph-color-border)] bg-[var(--ph-color-pearl)] p-4">
              <Breadcrumbs
                items={[
                  { label: "Foundation", href: "/" },
                  { label: "Design System", href: "#design-system" },
                  { label: "Primitives" },
                ]}
              />
              <div className="flex flex-wrap gap-2">
                <NavLink href="#brand" active>
                  Brand Tokens
                </NavLink>
                <NavLink href="#backend">Backend Probe</NavLink>
                <Button size="sm" variant="secondary" onClick={() => setModalOpen(true)}>
                  Open Sample Modal
                </Button>
              </div>
            </div>

            <Tabs
              items={[
                {
                  id: "alerts",
                  label: "Alerts & Feedback",
                  badge: 4,
                  content: (
                    <Stack gap="3">
                      {alertVisible && (
                        <Alert
                          variant="info"
                          title="Staging Environment Active"
                          onDismiss={() => setAlertVisible(false)}
                        >
                          Connected to the local FastAPI modular monolith with cookie-based session
                          support and correlation ID tracing.
                        </Alert>
                      )}
                      <Alert variant="success" title="Design Tokens Verified">
                        All colour, spacing, radius, and typography tokens match PH-IMPL-001.
                      </Alert>
                      <Alert variant="warning" title="Public Website Deferred">
                        HOMEPAGE (PUB-01) and 12 public screens remain locked until Lead Architect
                        approval of PH-FE-001.
                      </Alert>
                    </Stack>
                  ),
                },
                {
                  id: "table",
                  label: "Table & Pagination",
                  badge: 3,
                  content: (
                    <Stack gap="3">
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>Token / Primitive</TableHead>
                            <TableHead>Category</TableHead>
                            <TableHead>WCAG Status</TableHead>
                            <TableHead>Governance</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          <TableRow>
                            <TableCell className="font-medium">Midnight Navy (#0B1F3B)</TableCell>
                            <TableCell>Core Brand</TableCell>
                            <TableCell>
                              <Badge variant="success">15.25:1 AAA</Badge>
                            </TableCell>
                            <TableCell>Locked v1.0</TableCell>
                          </TableRow>
                          <TableRow>
                            <TableCell className="font-medium">Input Border (#5D6875)</TableCell>
                            <TableCell>UI Extension</TableCell>
                            <TableCell>
                              <Badge variant="success">5.25:1 AA</Badge>
                            </TableCell>
                            <TableCell>BRAND-DEC-06</TableCell>
                          </TableRow>
                          <TableRow>
                            <TableCell className="font-medium">Quarantined SVG Traces</TableCell>
                            <TableCell>Brand Assets</TableCell>
                            <TableCell>
                              <Badge variant="error">Blocked</Badge>
                            </TableCell>
                            <TableCell>ESLint + Test Guard</TableCell>
                          </TableRow>
                        </TableBody>
                      </Table>
                      <Pagination
                        page={page}
                        totalPages={3}
                        hasNext={page < 3}
                        hasPrev={page > 1}
                        totalItems={9}
                        onPageChange={setPage}
                      />
                    </Stack>
                  ),
                },
                {
                  id: "states",
                  label: "Loading, Empty & Error States",
                  content: (
                    <Grid cols={2} gap="4">
                      <LoadingState message="Synchronizing with FastAPI backend..." />
                      <div className="space-y-3 rounded-[var(--ph-radius-lg)] border border-[var(--ph-color-border)] p-5">
                        <div className="flex items-center gap-3">
                          <Spinner size="sm" />
                          <Text variant="supporting" tone="secondary">
                            Skeleton placeholder preview
                          </Text>
                        </div>
                        <Skeleton className="h-5 w-2/3" />
                        <Skeleton className="h-4 w-full" />
                        <Skeleton className="h-4 w-4/5" />
                      </div>
                      <EmptyState
                        title="No Appointments Scheduled"
                        description="Empty state primitive with clear guidance and optional primary action."
                        icon={<ShieldCheck className="h-5 w-5" />}
                        action={<Button size="sm">Browse Professionals</Button>}
                      />
                      <ErrorState
                        title="Sample Standardized API Error"
                        message="Your session could not be verified. Please sign in again."
                        errorCode="SESSION_EXPIRED"
                        correlationId="8f14e45f-ea7b-4a92-9c2d-3b4e10d12a01"
                        onRetry={() => {}}
                      />
                    </Grid>
                  ),
                },
              ]}
            />
          </Stack>
        </CardContent>
        <CardFooter>
          <Text variant="caption" tone="secondary">
            All components consume CSS variables from <code>styles/psychhub-tokens.css</code> and{" "}
            <code>styles/ui-extension-tokens.css</code>.
          </Text>
          <Badge variant="info">Responsive: Mobile / Tablet / Desktop</Badge>
        </CardFooter>
      </Card>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Accessible Modal Foundation"
        description="Supports Escape key dismissal, backdrop click, and ARIA dialog semantics."
        footer={
          <>
            <Button variant="outline" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => setModalOpen(false)}>
              Confirm
            </Button>
          </>
        }
      >
        <Text variant="body">
          This modal uses the official White surface (<code>#FFFFFF</code>), 16px border radius (
          <code>--ph-radius-lg</code>), and restrained Navy backdrop scrim.
        </Text>
      </Modal>
    </Stack>
  );
}
