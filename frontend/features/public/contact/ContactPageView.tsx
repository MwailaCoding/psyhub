"use client";

import React, { useId, useState } from "react";
import Link from "next/link";
import { ArrowRight, HelpCircle, Send } from "lucide-react";
import { PublicArtwork } from "@/components/public/PublicArtwork";
import { PublicAccentPhrase, PublicEyebrow } from "@/components/public/PublicHero";
import { PublicPageShell } from "@/components/public/PublicPageShell";
import { PublicSection } from "@/components/public/PublicSection";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Textarea } from "@/components/ui/Textarea";
import { Heading, Text } from "@/components/ui/Typography";
import { ApiClientError } from "@/lib/api";
import { publicService } from "@/services";
import type {
  ContactEnquiryCategory,
  ContactEnquiryResponseDTO,
} from "@/types/domain";

const MAX_MESSAGE_LENGTH = 1000;

const CATEGORY_OPTIONS: { value: ContactEnquiryCategory | ""; label: string }[] = [
  { value: "", label: "Select an enquiry category" },
  { value: "general", label: "General enquiry" },
  { value: "professional-services", label: "Professional services" },
  { value: "booking", label: "Appointment or booking" },
  { value: "programmes", label: "Programmes and learning" },
  { value: "payments", label: "Payments" },
  { value: "account", label: "Account assistance" },
  { value: "technical", label: "Technical support" },
  { value: "other", label: "Other" },
];

interface FormValues {
  full_name: string;
  email: string;
  category: string;
  subject: string;
  message: string;
}

type FormErrors = Partial<Record<keyof FormValues, string>>;

function validateContactForm(values: FormValues): FormErrors {
  const errors: FormErrors = {};
  if (!values.full_name.trim()) {
    errors.full_name = "Full name is required.";
  }
  const trimmedEmail = values.email.trim();
  if (!trimmedEmail) {
    errors.email = "Email address is required.";
  } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
    errors.email = "Enter a valid email address.";
  }
  if (!values.category) {
    errors.category = "Select an enquiry category.";
  }
  if (!values.subject.trim()) {
    errors.subject = "Subject is required.";
  }
  const trimmedMsg = values.message.trim();
  if (!trimmedMsg) {
    errors.message = "Message is required.";
  } else if (values.message.length > MAX_MESSAGE_LENGTH) {
    errors.message = `Message must be ${MAX_MESSAGE_LENGTH} characters or fewer.`;
  }
  return errors;
}

export interface ContactPageViewProps {
  /** Strictly false by default (`CONFLICT-15`); only true in explicit dev tests. */
  useDevMock?: boolean;
}

/**
 * PUB-10 Contact Us View (`/contact`).
 * Reproduces `PUB-10_contact.png` with 5 required validated fields, live
 * `0 / 1,000` character counter, non-clinical emergency disclosure, zero invented
 * contact details, and honest handling of backend `404` (`CONFLICT-15`).
 */
export function ContactPageView({ useDevMock = false }: ContactPageViewProps) {
  const formId = useId();
  const [values, setValues] = useState<FormValues>({
    full_name: "",
    email: "",
    category: "",
    subject: "",
    message: "",
  });
  const [fieldErrors, setFieldErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<{
    message: string;
    code?: string;
    correlationId?: string;
  } | null>(null);
  const [submittedReceipt, setSubmittedReceipt] =
    useState<ContactEnquiryResponseDTO | null>(null);

  const handleFieldChange = (field: keyof FormValues, value: string) => {
    setValues((prev) => ({ ...prev, [field]: value }));
    setFieldErrors((prev) => {
      if (!prev[field]) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;

    const errors = validateContactForm(values);
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setSubmitting(true);
    setSubmitError(null);

    try {
      const res = await publicService.submitContactEnquiry(
        {
          full_name: values.full_name.trim(),
          email: values.email.trim(),
          category: values.category,
          subject: values.subject.trim(),
          message: values.message.trim(),
        },
        { useDevMock },
      );
      setSubmittedReceipt(res.data);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setSubmitError({
          message: err.isNotFoundError
            ? "Public enquiry submission is currently unavailable while this endpoint is being connected on the backend. Your entered message has been preserved below."
            : err.message,
          code: err.errorCode,
          correlationId: err.correlationId,
        });
      } else {
        setSubmitError({
          message: "Unable to send your enquiry right now. Your details remain intact below.",
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PublicPageShell surface="pearl">
      <PublicSection surface="pearl" spacing="lg" className="ph-hero-wash">
        <div className="relative grid items-start gap-10 lg:grid-cols-[0.95fr_1.05fr] lg:gap-14">
          {/* Left Intro Column */}
          <div className="space-y-6">
            <PublicEyebrow>CONTACT US</PublicEyebrow>

            <Heading level="h1" tone="navy" className="text-[38px] sm:text-[46px]">
              Get in <PublicAccentPhrase>touch.</PublicAccentPhrase>
            </Heading>

            <Text tone="secondary" className="max-w-lg text-[16px] sm:text-[17px] leading-relaxed">
              Have a question, feedback or a specific enquiry? Send us a message and
              we&apos;ll direct it to the right team.
            </Text>

            <Alert
              variant="info"
              title="Non-clinical enquiry boundary"
              className="max-w-lg"
            >
              This enquiry form is for platform questions only and is not monitored for
              medical emergencies or crisis support. Please do not include sensitive
              clinical details, passwords, or payment details.
            </Alert>

            <div className="pt-1">
              <Link
                href="/faqs"
                className="inline-flex items-center gap-2 text-[15px] font-semibold text-[var(--ph-color-slate-blue)] underline underline-offset-4 transition-colors hover:text-[var(--ph-color-midnight-navy)]"
              >
                <HelpCircle className="h-4 w-4" aria-hidden="true" />
                <span>Browse Frequently Asked Questions</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>

            <div className="hidden pt-4 lg:block max-w-[260px] opacity-85">
              <PublicArtwork variant="leaf-cluster" tone="mixed" />
            </div>
          </div>

          {/* Right Elevated Form Card */}
          <div className="rounded-[24px] border border-[var(--ph-color-border)] bg-[var(--ph-color-surface-white)] p-6 sm:p-8 lg:p-10 shadow-md">
            {submittedReceipt ? (
              <div className="space-y-5">
                <Alert variant="success" title="Enquiry received">
                  <p>{submittedReceipt.message}</p>
                  <p className="mt-2 font-mono text-[12px]">
                    Reference: {submittedReceipt.reference_id}
                  </p>
                </Alert>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setSubmittedReceipt(null);
                    setValues({
                      full_name: "",
                      email: "",
                      category: "",
                      subject: "",
                      message: "",
                    });
                  }}
                >
                  Send another enquiry
                </Button>
              </div>
            ) : (
              <form
                onSubmit={(e) => void handleSubmit(e)}
                noValidate
                className="space-y-5"
              >
                {submitError && (
                  <Alert
                    variant="error"
                    title="Public enquiry submission is currently unavailable"
                  >
                    <p>{submitError.message}</p>
                    {(submitError.code || submitError.correlationId) && (
                      <p className="mt-2 font-mono text-[12px]">
                        {submitError.code ? `Code: ${submitError.code}` : ""}
                        {submitError.code && submitError.correlationId ? " | " : ""}
                        {submitError.correlationId
                          ? `Ref: ${submitError.correlationId}`
                          : ""}
                      </p>
                    )}
                  </Alert>
                )}

                <FormField
                  label="Full name"
                  htmlFor={`${formId}-full-name`}
                  required
                  error={fieldErrors.full_name}
                >
                  <Input
                    id={`${formId}-full-name`}
                    name="full_name"
                    type="text"
                    required
                    placeholder="Enter your full name"
                    value={values.full_name}
                    onChange={(e) => handleFieldChange("full_name", e.target.value)}
                    hasError={Boolean(fieldErrors.full_name)}
                  />
                </FormField>

                <FormField
                  label="Email address"
                  htmlFor={`${formId}-email`}
                  required
                  error={fieldErrors.email}
                >
                  <Input
                    id={`${formId}-email`}
                    name="email"
                    type="email"
                    required
                    placeholder="you@example.com"
                    value={values.email}
                    onChange={(e) => handleFieldChange("email", e.target.value)}
                    hasError={Boolean(fieldErrors.email)}
                  />
                </FormField>

                <FormField
                  label="Enquiry category"
                  htmlFor={`${formId}-category`}
                  required
                  error={fieldErrors.category}
                >
                  <Select
                    id={`${formId}-category`}
                    name="category"
                    required
                    value={values.category}
                    onChange={(e) => handleFieldChange("category", e.target.value)}
                    options={CATEGORY_OPTIONS}
                    hasError={Boolean(fieldErrors.category)}
                  />
                </FormField>

                <FormField
                  label="Subject"
                  htmlFor={`${formId}-subject`}
                  required
                  error={fieldErrors.subject}
                >
                  <Input
                    id={`${formId}-subject`}
                    name="subject"
                    type="text"
                    required
                    placeholder="Brief summary of your enquiry"
                    value={values.subject}
                    onChange={(e) => handleFieldChange("subject", e.target.value)}
                    hasError={Boolean(fieldErrors.subject)}
                  />
                </FormField>

                <FormField
                  label="Message"
                  htmlFor={`${formId}-message`}
                  required
                  error={fieldErrors.message}
                  hint="Keep your message clear and concise."
                >
                  <div className="space-y-1.5">
                    <Textarea
                      id={`${formId}-message`}
                      name="message"
                      required
                      rows={5}
                      maxLength={MAX_MESSAGE_LENGTH}
                      placeholder="Tell us how we can help..."
                      value={values.message}
                      onChange={(e) => handleFieldChange("message", e.target.value)}
                      hasError={Boolean(fieldErrors.message)}
                    />
                    <p className="text-right font-mono text-[12px] text-[var(--ph-color-text-secondary)]">
                      {values.message.length.toLocaleString()} /{" "}
                      {MAX_MESSAGE_LENGTH.toLocaleString()}
                    </p>
                  </div>
                </FormField>

                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  loading={submitting}
                  leftIcon={<Send className="h-4 w-4" aria-hidden="true" />}
                  className="w-full rounded-full"
                >
                  Send Enquiry
                </Button>
              </form>
            )}
          </div>
        </div>
      </PublicSection>
    </PublicPageShell>
  );
}
