import { z } from "zod";
const id = z.uuid(),
  version = z.number().int().positive(),
  nullable = z.string().nullable();
const timestamp = z.iso
  .datetime({ offset: true, local: true })
  .transform((value) =>
    /Z$|[+-]\d{2}:\d{2}$/.test(value) ? value : value + "Z",
  );
export const language = z.enum(["en", "hi", "mr"]);
export const profile = z.object({
  id,
  email: z.string(),
  display_name: z.string(),
});
export const token = z.object({
  access_token: z.string().min(1),
  token_type: z.literal("bearer"),
  expires_in: version,
});
export const draft = z.object({
  id,
  language,
  complaint_text: z.string(),
  locality: nullable,
  taluka: nullable,
  summary: nullable,
  state: z.string(),
  human_review_required: z.boolean(),
  version,
  updated_at: timestamp,
});
export const classification = z.object({
  candidate_category_id: id.nullable(),
  recommended_department_id: id.nullable(),
  state: z.enum(["proposed", "unclassified"]),
  source: z.literal("local_exact_name"),
});
export const analysis = z.object({
  draft,
  classification,
  extraction: z.object({
    problem_description: z.string(),
    source: z.literal("local_deterministic"),
    missing_information: z.array(z.string()),
  }),
});
export const agentIntakeEligibility = z.object({
  provider_available: z.boolean(),
  eligible: z.boolean(),
});
export const structuredIntakeEligibility = z.object({
  fixture_only: z.literal(true),
  provider_available: z.boolean(),
  eligible: z.boolean(),
});
export const structuredIntake = z.object({
  draft,
  classification,
  extraction: z.object({
    problem_description: z.string(),
    source: z.literal("local_deterministic"),
    missing_information: z.array(z.string()),
  }),
  advisory: z.object({
    source: z.literal("groq_advisory"),
    provider: z.enum(["fictional_transport", "groq_intake", "openai_intake"]),
    summary: z.string(),
    clarification_field: z
      .enum(["locality", "taluka", "incident_date"])
      .nullable(),
    clarification: z.string().nullable(),
    missing_information: z.array(
      z.enum(["locality", "taluka", "incident_date"]),
    ),
  }),
});
export const question = z.object({
  id,
  question_type: z.enum(["locality", "taluka", "onset"]),
  question: z.string(),
});
export const preview = z.object({
  draft,
  classification,
  clarification_answers: z.array(
    z.object({
      question_type: z.string(),
      answer: nullable,
      is_unknown: z.boolean(),
    }),
  ),
  preview_token: z.string().min(1),
});
export const agentTurn = z.object({
  draft,
  assistant_message: z.string(),
  status: z.enum(["questioning", "ready_for_preview", "unavailable"]),
  provider: z.enum(["openai_intake", "groq_intake"]).nullable().optional(),
  analysis: analysis.nullable().optional(),
  preview: preview.nullable().optional(),
});
export const grievance = z.object({
  id,
  reference: z.string(),
  status: z.string(),
  complaint_text: nullable,
  created_at: timestamp.nullable(),
  human_review_required: z.boolean(),
});
export const event = z.object({
  new_status: z.string(),
  reason_code: z.string(),
  created_at: timestamp,
});
export const workflow = z.object({
  run: id,
  revision: version,
  outcome: z.enum([
    "running",
    "waiting",
    "registered",
    "advisory",
    "cancelled",
    "unavailable",
    "denied",
    "conflict",
    "reconcile",
    "budget_exhausted",
  ]),
  gate: z
    .enum([
      "clarification",
      "confirmation",
      "classification_review",
      "sensitive_review",
      "duplicate_review",
      "escalation_review",
    ])
    .nullable(),
  interrupt_id: id.nullable(),
  resource_version: version.nullable(),
  registered_grievance: id.nullable(),
  target: id.nullable(),
});
export type Draft = z.infer<typeof draft>;
export type Preview = z.infer<typeof preview>;
export type Flow = z.infer<typeof workflow>;
export type Locale = z.infer<typeof language>;
