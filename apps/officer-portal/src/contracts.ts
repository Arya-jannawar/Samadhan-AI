import { liveRule } from "./liveSchema";
import { z } from "zod";
export const profile = z.object({
  id: z.uuid(),
  email: z.string(),
  display_name: z.string(),
});
export const token = z.object({
  token_type: z.literal("bearer"),
  access_token: z.string().min(1),
  expires_in: z.number().int().positive(),
});
export const option = z.object({ id: z.uuid(), name: z.string() });
export const access = z.object({
  departments: option.extend({ assign: z.boolean() }).array(),
  role_scope: z.enum(["admin", "supervisor", "officer"]).optional(),
  admin: z.boolean(),
  audit: z.boolean(),
});
export const record = z.object({
  id: z.uuid(),
  reference: z.string(),
  status: z.string(),
  version: z.number().int().positive(),
  category: z.uuid().nullable(),
  department: z.uuid().nullable(),
  created_at: z.string().nullable(),
  review: z.boolean(),
  priority: z.string().optional(),
  review_deadline: z.string().nullable().optional(),
  escalation_status: z.string().nullable().optional(),
  department_name: z.string().optional(),
});
export const queue = z.object({
  total: z.number().int().nonnegative().optional(),
  initial_review_count: z.number().int().nonnegative().nullable().optional(),
  categories: option.array().optional(),
  counts: z.record(z.string(), z.number().int().nonnegative()),
  items: record.array(),
});
export const decision = z.object({
  actor_type: z.enum(["SYSTEM", "HUMAN"]).optional(),
  id: z.uuid(),
  version: z.number(),
  action: z.string(),
  note: z.string().nullable(),
  at: z.string(),
});
const advisory = z.discriminatedUnion("state", [
  z.object({ state: z.enum(["unsupported", "policy_withheld", "unavailable"]) }),
  z.object({
    state: z.literal("advisory"), model: z.string(), summary: z.string(),
    sentiment: z.enum(["positive", "neutral", "negative"]).nullable(),
    confidence: z.number().min(0).max(1).nullable(),
  }),
]);
export const policyGate = z.object({
  reason: z.enum([
    "awaiting_classification",
    "restricted_category_policy",
    "routine_auto_resolution_candidate",
    "human_review_queue",
  ]),
  human_review_required: z.boolean(),
  sensitive: z.boolean().nullable(),
  identity_hiding: z.boolean().nullable(),
  auto_resolution_allowed: z.boolean(),
  auto_close_forbidden: z.boolean(),
  advisory_withheld: z.boolean(),
});
export const detail = record.extend({
  live: liveRule.nullish(),
  answers: z.record(z.string(),z.union([z.string(),z.boolean(),z.number()])).optional(),
  policy: policyGate.optional(),
  advisory: advisory.optional(),
  citizen_service:z.string().nullable().optional(),
  statement: z.string().nullable(),
  locality: z.string().nullable(),
  taluka: z.string().nullable(),
  assignee: z.uuid().nullable(),
  events: z.object({ status: z.string(), at: z.string() }).array(),
  history: decision.array(),
  reassignment_history: decision.array().optional(),
  pending_escalations: z.uuid().array().default([]),
});
export const options = z.object({
  categories: option.array(),
  transfers: option.array().optional(),
  officers: option
    .extend({
      priority_tier: z.string().optional(),
      role_label: z.string().optional(),
    })
    .array(),
});
export const adminSchemas = {
  departments: option.extend({code:z.string().optional()}).array(),
  categories: z
    .object({
      name: z.string(),
      code: z.string().optional(), subcategory:z.string().nullable().optional(), department:z.string().optional(),
      is_sensitive: z.boolean().nullable(),
      is_identity_hiding: z.boolean().nullable(),
    })
    .array(),
  users: z.object({ id: z.uuid(), is_active: z.boolean() }).array(),
  grants: z.object({ code: z.string(), permission: z.string() }).array(),
  assignments: z
    .object({ user_id: z.uuid(), code: z.string(), department: z.string().nullable() })
    .array(),
  audit: z
    .object({
      created_at: z.string(),
      reference: z.string().nullable().optional(),
      correlation_id: z.uuid(),
      action: z.enum([
        "case.route",
        "case.transfer",
        "case.assign",
        "case.start",
        "case.resolve",
        "case.accept",
        "case.dispute",
      ]),
      outcome: z.literal("succeeded"),
      reason_code: z.string(),
    })
    .array(),
};
