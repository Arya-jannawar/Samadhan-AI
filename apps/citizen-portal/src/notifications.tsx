import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { api } from "./api";
import { useLang } from "./i18n";
import { Notice } from "./common";
const events = {
  registered: ["Registered", "शिकायत दर्ज हुई", "तक्रार नोंदवली"],
  routed: ["Routed", "विभाग को भेजी गई", "विभागाकडे पाठवली"],
  assigned: ["Assigned", "अधिकारी नियुक्त", "अधिकारी नियुक्त"],
  resolution_submitted: ["Resolution submitted", "समाधान प्रस्तुत", "उपाय सादर केला"],
  resolution_accepted: ["Resolution accepted", "समाधान स्वीकार किया", "उपाय स्वीकारला"],
  reopened: ["Reopened", "शिकायत फिर से खोली गई", "तक्रार पुन्हा उघडली"],
  escalation_approved: ["Escalation approved", "वरिष्ठ समीक्षा स्वीकृत", "वरिष्ठ पुनरावलोकन मंजूर"],
};
const statuses = {
  pending: ["Pending", "लंबित", "प्रलंबित"],
  failed: ["Failed", "विफल", "अयशस्वी"],
  simulated: ["Simulated", "अनुकरण", "अनुकरण"],
};
const items = z.array(
  z.object({
    id: z.uuid(),
    kind: z.enum(Object.keys(events) as (keyof typeof events)[]),
    status: z.enum(["pending", "failed", "simulated"]),
  }),
);
export function Notifications({ id }: { id: string }) {
  const { locale } = useLang(),
    index = locale === "hi" ? 1 : locale === "mr" ? 2 : 0,
    path = "/automation/mine/" + id + "/notifications";
  const q = useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => api(path, items, { signal }),
  });
  return (
    <section>
      <h3>
        {
          {
            en: "Simulated notifications",
            hi: "अनुकरण सूचनाएँ",
            mr: "अनुकरणातील सूचना",
          }[locale]
        }
      </h3>
      <Notice error={q.error} />
      {!q.isError && q.data?.map((n) => (
        <p key={n.id}>
          {events[n.kind][index]} · {statuses[n.status][index]}
        </p>
      ))}
    </section>
  );
}
