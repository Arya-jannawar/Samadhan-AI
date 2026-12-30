import { useRef, useState } from "react";
import { z } from "zod";
import { saveSupportingFile } from "../../../packages/ui/supporting-file";
import { api } from "./api";
import { Button } from "./components/ui/button";
import { comparePhotos, describePhoto } from "./photoComparison";
import { Notice, Panel, useAction, useRead } from "./ui";

const photo = z.object({ locality:z.string().nullish(), captured_at:z.string().nullish(), media: z.enum(["image/png", "image/jpeg"]), sha256: z.string() });
const review = z.object({
  id: z.uuid(), case_version: z.number(), created_at: z.string(),
  approved:z.boolean().nullish(), changed_regions:z.number(), exact_reuse: z.boolean(), reported_match: z.string(), requires_human_review: z.literal(true),
  before: photo, after: photo,
});

async function encodePhoto(file: File, locality: string, captured: string) {
  const data = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(reader.error);
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.readAsDataURL(file);
  });
  return {
    data, media: file.type, locality: locality.trim() || null,
    captured_at: captured ? new Date(captured).toISOString() : null,
  };
}

export function FieldVerification({ senior, statement, locality, dep, gid, version }: {
  senior?:boolean; statement: string; locality: string | null; dep: string; gid: string; version: number;
}) {
  const before = useRef<HTMLInputElement>(null);
  const after = useRef<HTMLInputElement>(null);
  const [comparison, setComparison] = useState<ReturnType<typeof comparePhotos>>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [beforePlace, setBeforePlace] = useState("");
  const [afterPlace, setAfterPlace] = useState("");
  const [beforeTime, setBeforeTime] = useState("");
  const [afterTime, setAfterTime] = useState("");
  const [saved, setSaved] = useState(false);
  const requestId = useRef("");
  const url = "/casework/departments/" + dep + "/cases/" + gid + "/field-reviews";
  const entries = useRead(url, review.array());
  const download = useAction();
  const place = (value: string) => value.trim().toLocaleLowerCase();
  async function save() {
    const a = before.current?.files?.[0];
    const b = after.current?.files?.[0];
    if (!a || !b || !comparison || busy) return;
    setBusy(true);
    setError("");
    try {
      await api(url, review, { method: "POST", body: {
        request_id: requestId.current,
        case_version: version,
        before: await encodePhoto(a, beforePlace, beforeTime),
        after: await encodePhoto(b, afterPlace, afterTime),
        reported_match: comparison.similarity,
        changed_regions: comparison.changedTiles,
      } });
      setSaved(true);
      await entries.refetch();
    } catch {
      setError("Could not save the review. Check your access and case version, or retry the same submission.");
    } finally {
      setBusy(false);
    }
  }
  return <Panel title="Field photo review">
    <Notice error={entries.error || download.error} />
    {entries.data?.map(row => <article key={row.id}>
      <p>{row.created_at.slice(0, 10)} · Case version {row.case_version} · {row.approved==null?"Human review required":row.approved?"Human review complete":"Further evidence requested"}</p>
      <p>{row.changed_regions} of 64 regions changed. Check the reported issue against both originals.</p>
      <p>{!row.before.locality || !row.after.locality ? "Location missing · request a landmark" :
        place(row.before.locality)!==place(row.after.locality) || (locality && place(locality)!==place(row.after.locality)) ?
        "Location mismatch · verify the site" : "Entered locations match"}</p>
      <p>{!row.before.captured_at || !row.after.captured_at ? "Time missing · request original timestamps" :
        row.before.captured_at>=row.after.captured_at?"Check capture order":"Entered times are in order"}</p>
      {senior && row.approved==null && row.case_version===version && import.meta.env.VITE_LIVE_POLICY==="true" &&
        [false,true].map(approved=><Button key={String(approved)} disabled={download.busy || (approved && row.exact_reuse)}
          onClick={()=>void download.act(async()=>{
            await api("/live/verify/"+row.id,z.object({saved:z.literal(true)}),{method:"POST",body:{approved}});
          })}>{approved?"I verified the repair evidence":"Request more evidence"}</Button>)}
      <p>{row.exact_reuse ? "Identical file contents" : "Reported visual result: " + row.reported_match}</p>
      {(["before", "after"] as const).map(side => (
        <Button key={side} type="button" disabled={download.busy} onClick={() => void download.act(async () => {
          const bytes = await api(url + "/" + row.id + "/" + side, z.instanceof(Blob), { download: true });
          saveSupportingFile(bytes, "field-" + side + (row[side].media === "image/png" ? ".png" : ".jpg"));
        })}>Download {side} photo</Button>
      ))}
    </article>)}
    <details>
      <summary>Compare before and after photos locally</summary>
      <p>{statement}</p>
      {locality && <p>Reported locality · {locality}</p>}
      <form onSubmit={event => {
        event.preventDefault();
        const a = before.current?.files?.[0];
        const b = after.current?.files?.[0];
        if (!a || !b || busy) return;
        setComparison(undefined);
        setSaved(false);
        setError("");
        if ([a, b].some(file => file.size > 2 * 1024 * 1024)) {
          setError("Choose photos up to 2 MiB each.");
          return;
        }
        setBusy(true);
        void (async () => {
          try {
            const result = comparePhotos(await describePhoto(a), await describePhoto(b));
            requestId.current = crypto.randomUUID();
            setComparison(result);
          } catch {
            setError("The photos could not be compared. Use readable JPEG or PNG images up to 2 MiB and 24 megapixels.");
          } finally {
            setBusy(false);
          }
        })();
      }}>
        <fieldset disabled={busy}>
          <label>Before photo <input ref={before} required type="file" accept="image/jpeg,image/png"
            onChange={() => setComparison(undefined)} /></label>
          <label>After photo <input ref={after} required type="file" accept="image/jpeg,image/png"
            onChange={() => setComparison(undefined)} /></label>
          <label>Before location (if known)<input maxLength={255} value={beforePlace}
            onChange={event => setBeforePlace(event.target.value)} /></label>
          <label>After location (if known)<input maxLength={255} value={afterPlace}
            onChange={event => setAfterPlace(event.target.value)} /></label>
          <label>Before capture time (local, if known)<input type="datetime-local" value={beforeTime}
            onChange={event => setBeforeTime(event.target.value)} /></label>
          <label>After capture time (local, if known)<input type="datetime-local" value={afterTime}
            onChange={event => setAfterTime(event.target.value)} /></label>
          <Button disabled={busy}>{busy ? "Comparing…" : "Compare photos"}</Button>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
      {comparison && <div role="status">
        <ul>
          <li>{{
            exact: "The files are byte-for-byte identical.",
            near: "The photos have a nearly identical brightness pattern. Check for reuse or re-encoding.",
            crop: "One photo resembles a crop of the other.",
            uncertain: "The comparison found no strong match. A different view, lighting, site, or repair could explain the difference.",
          }[comparison.similarity]}</li>
          {comparison.comparable
            ? <li>{comparison.changedTiles} of 64 regions show a substantial brightness change.</li>
            : <li>One photo lacks enough contrast for a reliable visual comparison. Request a clearer view.</li>}
          <li>{!place(beforePlace) || !place(afterPlace)
            ? "Request missing capture locations."
            : place(beforePlace) !== place(afterPlace) || (locality && place(afterPlace) !== place(locality))
              ? "Entered locations differ. Ask for a matching landmark or verified site coordinates."
              : "Entered locations match. They still require verification."}</li>
          <li>{!beforeTime || !afterTime
            ? "Request missing capture times."
            : afterTime <= beforeTime ? "Capture times are out of sequence. Request the originals."
              : "Entered capture times are in order. They still require verification."}</li>
        </ul>
        <p>Human review required. Compare the originals against the reported issue before recording a resolution.</p>
        <Button type="button" disabled={busy || saved} onClick={() => void save()}>
          {saved ? "Review saved" : "Save photos and observations"}
        </Button>
      </div>}
    </details>
  </Panel>;
}
