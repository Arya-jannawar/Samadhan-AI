import { z } from "zod";
import { saveSupportingFile } from "../../../packages/ui/supporting-file";
import { api } from "./api";
import { Button } from "./components/ui/button";
import { Notice, Panel, useAction, useRead, useText } from "./ui";

const info = z.object({ name: z.string(), size: z.number().int().positive() }).nullable();

export function SupportingFile({ caseId }: { caseId: string }) {
  const path = "/supporting-files/cases/" + encodeURIComponent(caseId);
  const result = useRead(path + "?staff=true", info);
  const action = useAction();
  const t = useText();
  const attachment = result.data;
  if (!attachment) return null;
  return (
    <Panel title={t("Supporting file", "सहायक फ़ाइल", "पूरक फाइल")}>
      <Notice error={action.error} />
      <Button type="button" disabled={action.busy} onClick={() => action.act(async () => {
        const binary = await api(path + "/download?staff=true", z.instanceof(Blob), { download: true });
        saveSupportingFile(binary, attachment.name);
      })}>
        {t("Download file", "फ़ाइल डाउनलोड करें", "फाइल डाउनलोड करा")} · {attachment.name}
      </Button>
    </Panel>
  );
}
