import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { ExternalLink } from "lucide-react";
import { api, ApiError } from "./api";
import { useLang } from "./i18n";
import { Field, Notice, Panel, submit, useAction } from "./common";
import { Button } from "./components/ui/button";

const path = "/whatsapp/link";
const statusSchema = z.object({
  linked: z.boolean(),
  business_number: z.string().regex(/^\d+$/),
});

export function WhatsAppSettings() {
  const { tr, locale } = useLang();
  const { act, pending, error } = useAction();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [copiedCmd, setCopiedCmd] = useState(false);
  const link = useQuery({
    queryKey: ["whatsapp-link"],
    queryFn: ({ signal }) => api(path, statusSchema, { signal }),
    refetchOnWindowFocus: true,
  });

  useEffect(() => {
    if (link.data?.linked && code) {
      setCode("");
      setCopiedCmd(false);
    }
  }, [link.data?.linked, code]);

  if (link.isPending || (link.error instanceof ApiError && link.error.status === 404)) return null;

  function disconnect() {
    void act(async () => {
      await api(path, z.object({ linked: z.boolean() }), { method: "DELETE" });
      setCode("");
      setPhone("");
      setCopiedCmd(false);
      await link.refetch();
    });
  }

  return (
    <Panel title={tr("Link your WhatsApp account", "अपना WhatsApp खाता जोड़ें", "तुमचे WhatsApp खाते जोडा")}>
      <Notice error={error || link.error} />
      <p className="mb-3 text-sm text-gov-muted">
        {tr(
          "Pairing only links your phone number to your account; it does not submit a grievance.",
          "पेयरिंग केवल आपके फ़ोन नंबर को खाते से जोड़ती है; इससे कोई शिकायत दर्ज नहीं होती।",
          "पेअरिंग फक्त तुमचा फोन नंबर खात्याशी जोडते; यामुळे तक्रार नोंदवली जात नाही.",
        )}
      </p>
      {link.data && (
        link.data.linked ? (
          <div className="space-y-3">
            <p className="text-sm font-medium text-emerald-700">
              {tr(
                "WhatsApp account linked. Send a message to start a reviewable draft, TRACK <reference> for status, or STOP to unlink.",
                "WhatsApp खाता जुड़ा है। समीक्षा योग्य मसौदे के लिए संदेश भेजें, स्थिति के लिए TRACK <संदर्भ> भेजें या हटाने के लिए STOP भेजें।",
                "WhatsApp खाते जोडलेले आहे. मसुद्यासाठी संदेश पाठवा, स्थितीसाठी TRACK <संदर्भ> किंवा वेगळे करण्यासाठी STOP पाठवा.",
              )}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button asChild variant="secondary">
                <a href={`https://wa.me/${link.data.business_number}`} target="_blank" rel="noreferrer">
                  <ExternalLink size={15} />
                  {tr("Open WhatsApp", "WhatsApp खोलें", "WhatsApp उघडा")}
                </a>
              </Button>
              <Button variant="secondary" onClick={disconnect} disabled={pending}>
                {tr("Unlink WhatsApp", "WhatsApp हटाएँ", "WhatsApp वेगळे करा")}
              </Button>
            </div>
          </div>
        ) : (
          <form
            onSubmit={(e) =>
              submit(e, () =>
                void act(async () => {
                  setCopiedCmd(false);
                  const result = await api(path, z.object({ code: z.string() }), {
                    method: "POST",
                    body: { phone, language: locale },
                  });
                  setCode(result.code);
                }),
              )
            }
          >
            <Field label={tr("WhatsApp number with country code", "देश कोड सहित WhatsApp नंबर", "देश कोडसह WhatsApp क्रमांक")}>
              <input
                type="tel"
                required
                pattern="[+]?[1-9][0-9]{6,14}"
                placeholder="+919000000000"
                value={phone}
                onChange={(e) => {
                  setPhone(e.target.value);
                  setCode("");
                  setCopiedCmd(false);
                }}
              />
            </Field>
            {code && (
              <div role="status" className="mb-4 space-y-2 rounded border border-gov-border bg-slate-50 p-3 text-sm">
                <p>
                  {tr(
                    "Pending link — send this command within 10 minutes from your number to",
                    "लंबित लिंकिंग — 10 मिनट के भीतर अपने नंबर से यह कमांड भेजें",
                    "प्रलंबित जोडणी — १० मिनिटांत तुमच्या क्रमांकावरून हा कमांड पाठवा",
                  )}{" "}
                  <a className="underline" href={`https://wa.me/${link.data.business_number}`} target="_blank" rel="noreferrer">
                    +{link.data.business_number}
                  </a>
                </p>
                <code className="block break-all select-all">LINK {code}</code>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={async () => {
                      await navigator.clipboard.writeText(`LINK ${code}`);
                      setCopiedCmd(true);
                    }}
                  >
                    {copiedCmd
                      ? tr("Copied", "कॉपी किया", "कॉपी झाले")
                      : tr("Copy pairing command", "कमांड कॉपी करें", "कमांड कॉपी करा")}
                  </Button>
                  <Button type="button" variant="secondary" onClick={() => void link.refetch()}>
                    {tr("Check connection", "कनेक्शन जाँचें", "जोडणी तपासा")}
                  </Button>
                  <Button type="button" variant="secondary" disabled={pending} onClick={disconnect}>
                    {tr("Cancel", "रद्द करें", "रद्द करा")}
                  </Button>
                </div>
              </div>
            )}
            <Button type="submit" disabled={pending}>
              {code
                ? tr("Replace code", "नया कोड", "नवीन कोड")
                : tr("Get linking code", "कोड प्राप्त करें", "कोड मिळवा")}
            </Button>
          </form>
        )
      )}
    </Panel>
  );
}
