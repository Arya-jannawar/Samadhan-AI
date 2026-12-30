import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { api, ApiError } from "./api";
import { useLang } from "./i18n";
import { Field, Notice, Panel, submit, useAction } from "./common";
import { Button } from "./components/ui/button";

const path = "/whatsapp/link";
const status = z.object({ linked: z.boolean(), business_number: z.string().regex(/^\d+$/) });

export function WhatsAppSettings() {
  const { tr, locale } = useLang();
  const { act, pending, error } = useAction();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const link = useQuery({
    queryKey: ["whatsapp-link"],
    queryFn: ({ signal }) => api(path, status, { signal }),
    refetchOnWindowFocus: true,
  });
  if (link.isPending || (link.error instanceof ApiError && link.error.status === 404)) return null;

  function disconnect() {
    void act(async () => {
      await api(path, z.object({ linked: z.boolean() }), { method: "DELETE" });
      setCode("");
      setPhone("");
      await link.refetch();
    });
  }

  return <Panel title="WhatsApp">
    <Notice error={error || link.error} />
    {link.data && (link.data.linked ? <>
      <p className="mb-4">{tr("Linked. Send a message to save a draft, TRACK followed by your reference to check status, or STOP to unlink.", "खाता जुड़ा है। मसौदा बनाने के लिए संदेश भेजें, स्थिति के लिए TRACK और संदर्भ संख्या भेजें या खाता हटाने के लिए STOP भेजें।", "खाते जोडले आहे. मसुद्यासाठी संदेश पाठवा, स्थितीसाठी TRACK आणि संदर्भ क्रमांक किंवा खाते वेगळे करण्यासाठी STOP पाठवा.")}</p>
      <Button variant="secondary" onClick={disconnect} disabled={pending}>{tr("Unlink WhatsApp","WhatsApp हटाएँ","WhatsApp वेगळे करा")}</Button>
    </> : <form onSubmit={e => submit(e, () => void act(async () => {
        const result = await api(path, z.object({code:z.string()}), {
          method:"POST", body:{phone,language:locale},
        });
        setCode(result.code);
      }))}>
      <p className="mb-4">{tr("Link your own number for 30 days. Messages create drafts for you to review in the portal.", "अपना नंबर 30 दिनों के लिए जोड़ें। संदेश से बना मसौदा पोर्टल पर जाँचें।", "तुमचा क्रमांक ३० दिवसांसाठी जोडा. संदेशातून तयार झालेला मसुदा पोर्टलवर तपासा.")}</p>
      <Field label={tr("WhatsApp number with country code","देश कोड सहित WhatsApp नंबर","देश कोडसह WhatsApp क्रमांक")}>
        <input type="tel" required pattern="[+]?[1-9][0-9]{6,14}" placeholder="+919000000000" value={phone} onChange={e=>{setPhone(e.target.value);setCode("");}} />
      </Field>
      {code && <div role="status" className="mb-4 space-y-2">
        <p>{tr("Send this command within 10 minutes from your number to","अपने नंबर से 10 मिनट के भीतर यह संदेश भेजें","तुमच्या क्रमांकावरून १० मिनिटांत हा संदेश पाठवा")} <a className="underline" href={"https://wa.me/"+link.data.business_number} target="_blank" rel="noreferrer">+{link.data.business_number}</a></p>
        <code className="block break-all select-all">LINK {code}</code>
        <Button type="button" variant="secondary" onClick={()=>void link.refetch()}>{tr("Check connection","कनेक्शन जाँचें","जोडणी तपासा")}</Button>
        <Button type="button" variant="secondary" disabled={pending} onClick={disconnect}>{tr("Cancel","रद्द करें","रद्द करा")}</Button>
      </div>}
      <Button type="submit" disabled={pending}>{code ? tr("Replace code","नया कोड","नवीन कोड") : tr("Get linking code","कोड प्राप्त करें","कोड मिळवा")}</Button>
    </form>)}
  </Panel>;
}
