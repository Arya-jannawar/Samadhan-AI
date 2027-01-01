import { useRef, useState } from "react";
import { z } from "zod";
import { saveSupportingFile } from "../../../packages/ui/supporting-file";
import { api } from "./api";
import { Button } from "./components/ui/button";
import { comparePhotos, describePhoto } from "./photoComparison";
import { Notice, Panel, useAction, useRead } from "./ui";

const photo = z.object({ locality:z.string().nullish(), captured_at:z.string().nullish(), media: z.enum(["image/png", "image/jpeg"]), sha256: z.string() });
const officerNotesSchema = z.object({
  changed: z.string().nullish(),
  matches: z.string().nullish(),
  suspicious: z.string().nullish(),
  uncertain: z.string().nullish(),
});
const review = z.object({
  id: z.uuid(), case_version: z.number(), created_at: z.string(),
  approved:z.boolean().nullish(), changed_regions:z.number(), exact_reuse: z.boolean(), reported_match: z.string(), requires_human_review: z.literal(true),
  before: photo, after: photo,
  officer_notes: officerNotesSchema.nullish(),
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

const evidenceItem = z.object({
  id: z.uuid(),
  side: z.enum(["before", "after"]),
  uploaded_by_name: z.string().nullable().optional(),
  media_type: z.enum(["image/png", "image/jpeg"]),
  sha256: z.string(),
  captured_at: z.string().nullable(),
  capture_source: z.string(),
  location_status: z.string(),
  coarse_locality: z.string().nullable(),
  coarse_latitude: z.number().nullable(),
  coarse_longitude: z.number().nullable(),
  precise_latitude: z.number().nullable(),
  precise_longitude: z.number().nullable(),
  accuracy_m: z.number().nullable(),
  created_at: z.string(),
});
const evidenceBundle = z.object({
  before: evidenceItem.nullable(),
  after: evidenceItem.nullable(),
  before_requested: z.boolean(),
  reviews: review.array(),
});
type EvidenceItem = z.infer<typeof evidenceItem>;

function captureOfficerGps(): Promise<{
  status: "consented" | "declined" | "unavailable";
  latitude: number | null;
  longitude: number | null;
  accuracy_m: number | null;
}> {
  if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
    return Promise.resolve({ status: "unavailable", latitude: null, longitude: null, accuracy_m: null });
  }
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        resolve({
          status: "consented",
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy_m: Number.isFinite(pos.coords.accuracy) ? pos.coords.accuracy : null,
        }),
      (err) =>
        resolve({
          status: err.code === 1 ? "declined" : "unavailable",
          latitude: null,
          longitude: null,
          accuracy_m: null,
        }),
      { enableHighAccuracy: false, timeout: 6000, maximumAge: 60000 },
    );
  });
}

function haversineMeters(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (d: number) => (d * Math.PI) / 180;
  const r = 6371000;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function formatLocationLine(item: EvidenceItem): string {
  if (item.precise_latitude != null && item.precise_longitude != null) {
    const acc = item.accuracy_m != null ? ` (±${Math.round(item.accuracy_m)} m)` : "";
    const loc = item.coarse_locality ? ` · ${item.coarse_locality}` : "";
    return `${item.location_status}${loc} · ${item.precise_latitude.toFixed(5)}, ${item.precise_longitude.toFixed(5)}${acc}`;
  }
  if (item.coarse_locality) {
    return `${item.location_status} · ${item.coarse_locality}`;
  }
  return `Location ${item.location_status}`;
}

export function FieldVerification({ senior, statement, locality, dep, gid, version }: {
  senior?:boolean; statement: string; locality: string | null; dep: string; gid: string; version: number;
}) {
  const before = useRef<HTMLInputElement>(null);
  const after = useRef<HTMLInputElement>(null);
  const afterCamera = useRef<HTMLInputElement>(null);
  const afterUpload = useRef<HTMLInputElement>(null);
  const [comparison, setComparison] = useState<ReturnType<typeof comparePhotos>>();
  const [evidenceComparison, setEvidenceComparison] = useState<ReturnType<typeof comparePhotos>>();
  const evidenceRequestId = useRef("");
  const [evidenceSaved, setEvidenceSaved] = useState(false);
  const [evidenceSaving, setEvidenceSaving] = useState(false);
  const [noteChanged, setNoteChanged] = useState("");
  const [noteMatches, setNoteMatches] = useState("");
  const [noteSuspicious, setNoteSuspicious] = useState("");
  const [noteUncertain, setNoteUncertain] = useState("");
  const [busy, setBusy] = useState(false);
  const [afterBusy, setAfterBusy] = useState(false);
  const [error, setError] = useState("");
  const [afterError, setAfterError] = useState("");
  const [beforePlace, setBeforePlace] = useState("");
  const [afterPlace, setAfterPlace] = useState("");
  const [beforeTime, setBeforeTime] = useState("");
  const [afterTime, setAfterTime] = useState("");
  const [saved, setSaved] = useState(false);
  const requestId = useRef("");
  const base = "/casework/departments/" + dep + "/cases/" + gid;
  const url = base + "/field-reviews";
  const entries = useRead(url, review.array());
  const evidence = useRead(base + "/evidence", evidenceBundle);
  const download = useAction();
  const place = (value: string) => value.trim().toLocaleLowerCase();

  async function handleOfficerAfter(file: File | undefined, source: "camera" | "upload") {
    if (!file || afterBusy) return;
    setAfterError("");
    if (file.type !== "image/jpeg" && file.type !== "image/png") {
      setAfterError("Choose a JPEG or PNG photo.");
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setAfterError("Choose a photo up to 2 MiB.");
      return;
    }
    setAfterBusy(true);
    try {
      const data = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(reader.error);
        reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
        reader.readAsDataURL(file);
      });
      const capturedAt = source === "camera" ? new Date().toISOString() : null;
      const gps = await captureOfficerGps();
      await api(base + "/after-photo", evidenceItem, {
        method: "POST",
        body: {
          media: file.type,
          data,
          captured_at: capturedAt,
          capture_source: source,
          location_status: gps.status,
          coarse_locality: locality?.trim() || null,
          latitude: gps.latitude,
          longitude: gps.longitude,
          accuracy_m: gps.accuracy_m,
        },
      });
      setEvidenceComparison(undefined);
      await evidence.refetch();
    } catch {
      setAfterError("Could not save after photo. Check department authorization and try again.");
    } finally {
      setAfterBusy(false);
    }
  }

  async function compareStoredEvidence() {
    const b = evidence.data?.before;
    const a = evidence.data?.after;
    if (!b || !a || afterBusy) return;
    setAfterError("");
    setAfterBusy(true);
    try {
      const [bBlob, aBlob] = await Promise.all([
        api(base + "/evidence/" + b.id + "/download", z.instanceof(Blob), { download: true }),
        api(base + "/evidence/" + a.id + "/download", z.instanceof(Blob), { download: true }),
      ]);
      const bFile = new File([bBlob], "before", { type: b.media_type });
      const aFile = new File([aBlob], "after", { type: a.media_type });
      evidenceRequestId.current = crypto.randomUUID();
      setEvidenceSaved(false);
      setEvidenceComparison(comparePhotos(await describePhoto(bFile), await describePhoto(aFile)));
    } catch {
      setAfterError("Could not compare stored before and after photos.");
    } finally {
      setAfterBusy(false);
    }
  }

  async function saveStoredEvidenceReview() {
    const b = evidence.data?.before;
    const a = evidence.data?.after;
    if (!b || !a || !evidenceComparison || evidenceSaving || evidenceSaved) return;
    setAfterError("");
    setEvidenceSaving(true);
    try {
      await api(url, review, {
        method: "POST",
        body: {
          request_id: evidenceRequestId.current || crypto.randomUUID(),
          case_version: version,
          before_evidence_id: b.id,
          after_evidence_id: a.id,
          reported_match: evidenceComparison.similarity,
          changed_regions: evidenceComparison.changedTiles,
          officer_notes: {
            changed: noteChanged.trim() || null,
            matches: noteMatches.trim() || null,
            suspicious: noteSuspicious.trim() || null,
            uncertain: noteUncertain.trim() || null,
          },
        },
      });
      setEvidenceSaved(true);
      await entries.refetch();
    } catch {
      setAfterError("Could not save the review. Check your access and case version, or retry the same submission.");
    } finally {
      setEvidenceSaving(false);
    }
  }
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
    <section aria-label="Case evidence workflow">
      <div>
        <h4>Citizen before evidence</h4>
        {evidence.data?.before ? (
          <div>
            <p>
              Source: {evidence.data.before.capture_source} ·{" "}
              {evidence.data.before.captured_at
                ? "Captured " + evidence.data.before.captured_at
                : "Capture time unavailable"}
            </p>
            <p>{formatLocationLine(evidence.data.before)}</p>
            <p>SHA-256: {evidence.data.before.sha256.slice(0, 12)}…</p>
            <Button type="button" disabled={download.busy} onClick={() => void download.act(async () => {
              const b = evidence.data!.before!;
              const bytes = await api(base + "/evidence/" + b.id + "/download", z.instanceof(Blob), { download: true });
              saveSupportingFile(bytes, "citizen-before" + (b.media_type === "image/png" ? ".png" : ".jpg"));
            })}>Download citizen before photo</Button>
          </div>
        ) : (
          <div>
            <p>No before photo provided</p>
            <Button
              type="button"
              disabled={download.busy || evidence.data?.before_requested}
              onClick={() => void download.act(async () => {
                await api(base + "/request-before-photo", z.object({ requested: z.literal(true) }), { method: "POST" });
                await evidence.refetch();
              })}
            >
              {evidence.data?.before_requested ? "Before photo requested" : "Request before photo"}
            </Button>
          </div>
        )}
      </div>

      <div>
        <h4>Officer after evidence</h4>
        <p className="muted">
          Staff capture disclosure: Capturing or uploading an after photo records your device time and requests current GPS coordinates for repair verification. If camera or GPS is unavailable, upload still proceeds with metadata marked unavailable.
        </p>
        <input
          ref={afterCamera}
          type="file"
          accept="image/jpeg,image/png"
          capture="environment"
          hidden
          aria-label="Capture after photo"
          onChange={(e) => void handleOfficerAfter(e.target.files?.[0], "camera")}
        />
        <input
          ref={afterUpload}
          type="file"
          accept="image/jpeg,image/png"
          hidden
          aria-label="Upload after photo"
          onChange={(e) => void handleOfficerAfter(e.target.files?.[0], "upload")}
        />
        <Button type="button" disabled={afterBusy} onClick={() => afterCamera.current?.click()}>
          Capture after photo
        </Button>
        <Button type="button" disabled={afterBusy} onClick={() => afterUpload.current?.click()}>
          Upload after photo
        </Button>
        {evidence.data?.after && (
          <div>
            <p>
              Uploaded by {evidence.data.after.uploaded_by_name ?? "Authorized officer"} ·{" "}
              {evidence.data.after.captured_at
                ? "Captured " + evidence.data.after.captured_at
                : "Capture time unavailable"}
            </p>
            <p>{formatLocationLine(evidence.data.after)}</p>
            <p>SHA-256: {evidence.data.after.sha256.slice(0, 12)}…</p>
            <Button type="button" disabled={download.busy} onClick={() => void download.act(async () => {
              const a = evidence.data!.after!;
              const bytes = await api(base + "/evidence/" + a.id + "/download", z.instanceof(Blob), { download: true });
              saveSupportingFile(bytes, "officer-after" + (a.media_type === "image/png" ? ".png" : ".jpg"));
            })}>Download officer after photo</Button>
          </div>
        )}
      </div>

      {evidence.data?.before && evidence.data?.after && (
        <div>
          <Button type="button" disabled={afterBusy} onClick={() => void compareStoredEvidence()}>
            {afterBusy ? "Comparing…" : "Compare citizen before & officer after"}
          </Button>
          {evidenceComparison && (
            <div role="status">
              <p><strong>Original complaint:</strong> {statement}</p>
              <h5>Automated visual &amp; metadata checks (advisory only)</h5>
              <ul>
                <li>{{
                  exact: "Warning: The before and after files are byte-for-byte identical. Flagged for human review.",
                  near: "Notice: Very similar brightness pattern — check for reuse or re-encoding. Flagged for human review.",
                  crop: "Notice: After photo resembles a crop of the before photo. Flagged for human review.",
                  uncertain: "Visual comparison is uncertain — lighting, angle, or repair changes may explain the difference.",
                }[evidenceComparison.similarity]}</li>
                <li>
                  {evidenceComparison.comparable
                    ? `${evidenceComparison.changedTiles} of 64 regions changed.`
                    : "Low contrast for reliable visual comparison — human review required."}
                </li>
                <li>
                  {evidence.data.before.precise_latitude != null &&
                  evidence.data.before.precise_longitude != null &&
                  evidence.data.after.precise_latitude != null &&
                  evidence.data.after.precise_longitude != null
                    ? `GPS distance between captures: ~${Math.round(haversineMeters(
                        evidence.data.before.precise_latitude,
                        evidence.data.before.precise_longitude,
                        evidence.data.after.precise_latitude,
                        evidence.data.after.precise_longitude,
                      ))} m.`
                    : "GPS comparison unavailable for one or both photos."}
                </li>
                <li>
                  {evidence.data.before.captured_at && evidence.data.after.captured_at
                    ? evidence.data.after.captured_at > evidence.data.before.captured_at
                      ? "Timestamps are in before -> after order."
                      : "Warning: Capture timestamps are out of order — check originals."
                    : "Capture timestamps unavailable for one or both photos."}
                </li>
              </ul>
              {(!evidenceComparison.comparable ||
                !evidence.data.before.captured_at ||
                !evidence.data.after.captured_at ||
                evidence.data.before.location_status !== "captured" ||
                evidence.data.after.location_status !== "captured") && (
                <div>
                  <p><strong>Evidence requests needed:</strong></p>
                  <ul>
                    {!evidenceComparison.comparable && (
                      <li>Request clearer photo evidence (poor image quality / low contrast).</li>
                    )}
                    {(!evidence.data.before.captured_at || !evidence.data.after.captured_at) && (
                      <li>Request original capture time for missing timestamp metadata.</li>
                    )}
                    {(evidence.data.before.location_status !== "captured" ||
                      evidence.data.after.location_status !== "captured") && (
                      <li>Request landmark or site location evidence for uncertain GPS.</li>
                    )}
                  </ul>
                </div>
              )}
              <p className="muted">
                Advisory only: Timestamps and GPS are supporting metadata, not proof (EXIF can be missing or altered). Independent human review is required before resolving.
              </p>
              <fieldset>
                <legend>Officer observations (editable checklist)</legend>
                <label>What appears to have changed
                  <input value={noteChanged} onChange={e => setNoteChanged(e.target.value)} maxLength={500} />
                </label>
                <label>What matches
                  <input value={noteMatches} onChange={e => setNoteMatches(e.target.value)} maxLength={500} />
                </label>
                <label>What looks suspicious
                  <input value={noteSuspicious} onChange={e => setNoteSuspicious(e.target.value)} maxLength={500} />
                </label>
                <label>What remains uncertain
                  <input value={noteUncertain} onChange={e => setNoteUncertain(e.target.value)} maxLength={500} />
                </label>
              </fieldset>
              <Button type="button" disabled={evidenceSaving || evidenceSaved || afterBusy} onClick={() => void saveStoredEvidenceReview()}>
                {evidenceSaving ? "Saving…" : evidenceSaved ? "Saved for independent review" : "Save for independent review"}
              </Button>
            </div>
          )}
        </div>
      )}
      {afterError && <p role="alert">{afterError}</p>}
    </section>
    {entries.data?.map(row => <article key={row.id}>
      <p>{row.created_at.slice(0, 10)} · Case version {row.case_version} · {row.approved==null?"Human review required":row.approved?"Human review complete":"Further evidence requested"}</p>
      <p><strong>Original complaint:</strong> {statement}</p>
      <div>
        <p><strong>Automated visual &amp; metadata checks (advisory only)</strong></p>
        <p>{row.changed_regions} of 64 regions changed. Check the reported issue against both originals.</p>
        <p>{!row.before.locality || !row.after.locality ? "Location missing · request a landmark" :
          place(row.before.locality)!==place(row.after.locality) || (locality && place(locality)!==place(row.after.locality)) ?
          "Location mismatch · verify the site" : "Entered locations match"}</p>
        <p>{!row.before.captured_at || !row.after.captured_at ? "Time missing · request original timestamps" :
          row.before.captured_at>=row.after.captured_at?"Check capture order":"Entered times are in order"}</p>
        <p>{row.exact_reuse ? "Identical file contents" : "Reported visual result: " + row.reported_match}</p>
      </div>
      {row.officer_notes && (row.officer_notes.changed || row.officer_notes.matches || row.officer_notes.suspicious || row.officer_notes.uncertain) && (
        <div>
          <p><strong>Officer observations</strong></p>
          <ul>
            {row.officer_notes.changed && <li>What appears to have changed: {row.officer_notes.changed}</li>}
            {row.officer_notes.matches && <li>What matches: {row.officer_notes.matches}</li>}
            {row.officer_notes.suspicious && <li>What looks suspicious: {row.officer_notes.suspicious}</li>}
            {row.officer_notes.uncertain && <li>What remains uncertain: {row.officer_notes.uncertain}</li>}
          </ul>
        </div>
      )}
      {senior && row.approved==null && row.case_version===version && import.meta.env.VITE_LIVE_POLICY==="true" &&
        [false,true].map(approved=><Button key={String(approved)} disabled={download.busy || (approved && row.exact_reuse)}
          onClick={()=>void download.act(async()=>{
            await api("/live/verify/"+row.id,z.object({saved:z.literal(true)}),{method:"POST",body:{approved}});
          })}>{approved?"I verified the repair evidence":"Request more evidence"}</Button>)}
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
