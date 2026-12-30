import { z } from "zod";
export const liveRule = z.object({
  version: z.string(), code: z.string(), department: z.string(), name: z.string(),
  deadline: z.string(), duty: z.string(), owner: z.string(), due: z.string(),
  review: z.boolean(), protected: z.boolean(), reminder: z.boolean(), urgent: z.boolean(),
  evidence: z.string(), hours: z.number().array(), webhook: z.string(),
  missing: z.object({prompt: z.string()}).array(),
  events: z.object({at: z.string(), reason: z.string(), deadline: z.string(),
    owner: z.string(), version: z.string()}).array(),
});
