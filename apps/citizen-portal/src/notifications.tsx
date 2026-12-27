import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { api } from "./api";
import { useLang } from "./i18n";
import { Notice } from "./common";
const items = z.array(
  z.object({
    id: z.uuid(),
    kind: z.string(),
    status: z.enum(["pending", "failed", "simulated"]),
  }),
);
export function Notifications({ id }: { id: string }) {
  const { locale } = useLang(),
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
      {q.data?.map((n) => (
        <p key={n.id}>
          {n.kind.replaceAll("_", " ")} · {n.status}
        </p>
      ))}
    </section>
  );
}
