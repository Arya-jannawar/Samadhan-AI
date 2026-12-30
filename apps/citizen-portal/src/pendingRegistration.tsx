import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { z } from "zod";
import { api, ApiError, cache, session } from "./api";
import { grievance, workflow } from "./contracts";
import { useLang } from "./i18n";

const changeEvent = "samadhan-registration-change";
const confirmation = z.object({
  confirmed: z.literal(true),
  expected_version: z.number().int().positive(),
  preview_token: z.string().min(1).max(4096),
});
const gate = workflow.pick({run:true,revision:true,interrupt_id:true});
const entry = z.object({ draft: z.uuid(), confirmation, gate:gate.optional() });
type Pending = z.infer<typeof entry>;
const activeRequests = new Set<string>();

// Keep only the signed approval for an already saved draft in this browser tab.
// It cannot authenticate a user or confirm anyone else's draft.
export function rememberRegistration(draft: string, payload: Pending["confirmation"], checkpoint?: Pending["gate"]) {
  const actor = session.get()?.id;
  if (!actor) throw new ApiError(401);
  const item = entry.parse({ draft, confirmation: payload, gate:checkpoint });
  const key = prefix(actor) + draft;
  sessionStorage.setItem(key, JSON.stringify(item));
  activeRequests.add(key);
  return (keepPending: boolean) => {
    activeRequests.delete(key);
    if (!keepPending) sessionStorage.removeItem(key);
    window.dispatchEvent(new Event(changeEvent));
  };
}

function prefix(actor: string) {
  return "samadhan.pending-registration." + actor + ".";
}

function entries(actor: string): [string, Pending][] {
  const result: [string, Pending][] = [];
  for (let i = 0; i < sessionStorage.length; i++) {
    const key = sessionStorage.key(i);
    if (!key?.startsWith(prefix(actor))) continue;
    try {
      const item = entry.parse(JSON.parse(sessionStorage.getItem(key) ?? ""));
      if (key === prefix(actor) + item.draft) result.push([key, item]);
    } catch {
      // Corrupt or obsolete records cannot authorize a submission.
    }
  }
  return result;
}

async function retryConfirmation(item: Pending, signal: AbortSignal) {
  if (!item.gate) {
    return api("/grievance-drafts/" + item.draft + "/confirm", grievance, {
      method: "POST", body: item.confirmation, signal,
    });
  }
  const {run, revision, interrupt_id}=item.gate;
  const url="/workflows/"+run;
  let state=await api(url,workflow,{signal});
  if (state.outcome==="waiting" && state.gate==="confirmation" &&
      state.revision===revision && state.interrupt_id===interrupt_id) {
    state=await api(url+"/resume",workflow,{method:"POST",signal,
      body:{decision:"confirm",revision,interrupt_id,confirmation:item.confirmation}});
  }
  if (state.outcome==="running") throw new ApiError(503);
  if (!state.registered_grievance) throw new ApiError(409);
  return api("/grievances/"+state.registered_grievance,grievance,{signal});
}

export function PendingRegistration({ actor }: { actor: string }) {
  const { tr } = useLang();
  const [count, setCount] = useState(0);
  const [registered, setRegistered] = useState<{ id: string; reference: string }>();
  const [review, setReview] = useState<string>();

  useEffect(() => {
    let disposed = false;
    let sending = false;
    const abort = new AbortController();
    async function drain() {
      if (disposed || sending || session.get()?.id !== actor) return;
      sending = true;
      try {
        let pending: ReturnType<typeof entries>;
        try {
          pending = entries(actor);
        } catch {
          return;
        }
        setCount(pending.length);
        if (!navigator.onLine) return;
        for (const [key, item] of pending) {
          if (disposed || session.get()?.id !== actor) return;
          if (activeRequests.has(key)) continue;
          try {
            const saved = await retryConfirmation(item,abort.signal);
            if (disposed) return;
            sessionStorage.removeItem(key);
            setRegistered(saved);
            void cache.invalidateQueries();
          } catch (error) {
            if (disposed || !(error instanceof ApiError)) return;
            if ([400, 403, 404, 409, 422].includes(error.status)) {
              sessionStorage.removeItem(key);
              setReview(item.draft);
            } else {
              // Keep the exact approval for reconnect, timeout, or expired login.
              break;
            }
          }
        }
        if (!disposed) setCount(entries(actor).length);
      } finally {
        sending = false;
      }
    }
    const retry = () => { void drain(); };
    window.addEventListener("online", retry);
    window.addEventListener(changeEvent, retry);
    const timer = window.setInterval(retry, 30_000);
    retry();
    return () => {
      disposed = true;
      abort.abort();
      window.clearInterval(timer);
      window.removeEventListener("online", retry);
      window.removeEventListener(changeEvent, retry);
    };
  }, [actor]);

  return (
    <div className="gov-container" role="status">
      {count > 0 && <p>{tr("Registration pending. This tab will retry when connected.",
        "पंजीकरण लंबित है। कनेक्शन मिलने पर यह टैब फिर कोशिश करेगा।",
        "नोंदणी प्रलंबित आहे. जोडणी झाल्यावर हा टॅब पुन्हा प्रयत्न करेल.")}</p>}
      {registered && <p>{tr("Registered", "पंजीकृत", "नोंदणीकृत")}{" "}
        <Link to={"/track/" + registered.id}>{registered.reference}</Link></p>}
      {review && <p><Link to={"/draft/" + review}>{tr("Review and confirm your draft again",
        "मसौदे की समीक्षा करके फिर पुष्टि करें", "मसुदा तपासून पुन्हा पुष्टी करा")}</Link></p>}
    </div>
  );
}
