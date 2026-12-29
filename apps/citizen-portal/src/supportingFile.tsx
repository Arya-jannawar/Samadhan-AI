import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { saveSupportingFile } from "../../../packages/ui/supporting-file";
import { api } from "./api";
import { Field, Notice, Panel, useAction } from "./common";
import { Button } from "./components/ui/button";
import { draft } from "./contracts";
import { useLang } from "./i18n";

const info = z.object({ name: z.string(), size: z.number().int().positive() }).nullable();

export function SupportingFile({
  path, version, onChange, busy,
}: {
  path: string;
  version?: number;
  onChange?: (method: "PUT" | "DELETE", file?: File) => void;
  busy?: boolean;
}) {
  const { locale, t } = useLang();
  const words = {
    en: ["Supporting file", "PDF, PNG or JPEG, up to 2 MiB", "Upload or replace", "Remove file", "Download file"],
    hi: ["सहायक फ़ाइल", "PDF, PNG या JPEG, अधिकतम 2 MiB", "अपलोड करें या बदलें", "फ़ाइल हटाएँ", "फ़ाइल डाउनलोड करें"],
    mr: ["पूरक फाइल", "PDF, PNG किंवा JPEG, कमाल 2 MiB", "अपलोड करा किंवा बदला", "फाइल काढा", "फाइल डाउनलोड करा"],
  }[locale];
  const [file, setFile] = useState<File>();
  const action = useAction();
  const result = useQuery({
    queryKey: ["supporting-file", path, version],
    queryFn: ({ signal }) => api(path, info, { signal }),
  });
  const attachment = result.data;
  return (
    <Panel title={words[0]}>
      <Notice error={result.error ?? action.error} />
      {result.isPending && <p role="status">{t("loading")}</p>}
      {attachment && (
        <Button type="button" variant="secondary" disabled={action.pending} onClick={() => action.act(async () => {
          const binary = await api(path + "/download", z.instanceof(Blob), { download: true });
          saveSupportingFile(binary, attachment.name);
        })}>
          {words[4]} · {attachment.name}
        </Button>
      )}
      {onChange && (
        <>
          <Field label={words[1]}>
            <input type="file" accept="application/pdf,image/jpeg,image/png"
              disabled={busy}
              onChange={(event) => setFile(event.target.files?.[0])} />
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="secondary"
              disabled={busy || !file || file.size > 2 * 1024 * 1024}
              onClick={() => onChange("PUT", file)}>
              {words[2]}
            </Button>
            {attachment && (
              <Button type="button" variant="quiet" disabled={busy} onClick={() => onChange("DELETE")}>{words[3]}</Button>
            )}
          </div>
        </>
      )}
      {!onChange && result.isSuccess && !attachment && <p>{t("empty")}</p>}
    </Panel>
  );
}

export function changeSupportingFile(path: string, version: number, method: "PUT" | "DELETE", file?: File) {
  return api(path + "?version=" + version, draft, { method, file });
}
