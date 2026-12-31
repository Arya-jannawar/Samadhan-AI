import { useRef, useState } from "react";
import { Camera, Upload, X } from "lucide-react";
import { z } from "zod";
import { api } from "./api";
import { Button } from "./components/ui/button";
import { useLang } from "./i18n";

export interface ConsentedLocationMeta {
  latitude: number;
  longitude: number;
  accuracy_m: number | null;
  coarse_locality: string | null;
}

export interface BeforePhotoPayload {
  media: "image/jpeg" | "image/png";
  data: string;
  captured_at: string | null;
  capture_source: "camera" | "upload";
  location_status: "consented" | "reused" | "declined" | "unavailable";
  coarse_locality: string | null;
  latitude: number | null;
  longitude: number | null;
  accuracy_m: number | null;
  fileName: string;
}

export const citizenBeforePhotoSchema = z.object({
  id: z.string(),
  media_type: z.string(),
  sha256: z.string(),
  captured_at: z.string().nullable(),
  capture_source: z.string(),
  location_status: z.string(),
  coarse_locality: z.string().nullable(),
  coarse_latitude: z.number().nullable(),
  coarse_longitude: z.number().nullable(),
  created_at: z.string(),
});

const MAX_BYTES = 2 * 1024 * 1024;

async function readBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(reader.error);
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.readAsDataURL(file);
  });
}

function captureDeviceLocation(): Promise<{
  status: "consented" | "declined" | "unavailable";
  latitude: number | null;
  longitude: number | null;
  accuracy_m: number | null;
}> {
  if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
    return Promise.resolve({
      status: "unavailable",
      latitude: null,
      longitude: null,
      accuracy_m: null,
    });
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

export async function uploadBeforePhoto(
  endpoint: string,
  photo: BeforePhotoPayload,
) {
  return api(endpoint, citizenBeforePhotoSchema, {
    method: "POST",
    body: {
      media: photo.media,
      data: photo.data,
      captured_at: photo.captured_at,
      capture_source: photo.capture_source,
      location_status: photo.location_status,
      coarse_locality: photo.coarse_locality,
      latitude: photo.latitude,
      longitude: photo.longitude,
      accuracy_m: photo.accuracy_m,
    },
  });
}

export function BeforePhotoControl({
  consentedLocation,
  localityText,
  value,
  onChange,
  onUpload,
  disabled,
}: {
  consentedLocation?: ConsentedLocationMeta | null;
  localityText?: string;
  value?: BeforePhotoPayload | null;
  onChange?: (photo: BeforePhotoPayload | null) => void;
  onUpload?: (photo: BeforePhotoPayload) => Promise<void>;
  disabled?: boolean;
}) {
  const { tr } = useLang();
  const cameraRef = useRef<HTMLInputElement>(null);
  const uploadRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [consentPhotoGps, setConsentPhotoGps] = useState(true);
  const [localPhoto, setLocalPhoto] = useState<BeforePhotoPayload | null>(null);
  const active = value !== undefined ? value : localPhoto;

  async function handleFile(file: File | undefined, source: "camera" | "upload") {
    if (!file) return;
    setError("");
    if (file.type !== "image/jpeg" && file.type !== "image/png") {
      setError(tr("Choose a JPEG or PNG photo.", "कृपया JPEG या PNG फ़ोटो चुनें।", "कृपया JPEG किंवा PNG फोटो निवडा."));
      return;
    }
    if (file.size > MAX_BYTES) {
      setError(tr("Photo must be 2 MiB or smaller.", "फ़ोटो 2 MiB से कम होनी चाहिए।", "फोटो २ MiB पेक्षा लहान असावा."));
      return;
    }
    setBusy(true);
    try {
      const data = await readBase64(file);
      const capturedAt = source === "camera" ? new Date().toISOString() : null;
      let locStatus: BeforePhotoPayload["location_status"] = "unavailable";
      let lat: number | null = null;
      let lon: number | null = null;
      let acc: number | null = null;
      let coarseLoc: string | null = localityText?.trim() || null;

      if (consentedLocation) {
        locStatus = "reused";
        lat = consentedLocation.latitude;
        lon = consentedLocation.longitude;
        acc = consentedLocation.accuracy_m;
        coarseLoc = coarseLoc || consentedLocation.coarse_locality;
      } else if (source === "camera" && consentPhotoGps) {
        const gps = await captureDeviceLocation();
        locStatus = gps.status;
        lat = gps.latitude;
        lon = gps.longitude;
        acc = gps.accuracy_m;
      } else if (!consentPhotoGps) {
        locStatus = "declined";
      }

      const payload: BeforePhotoPayload = {
        media: file.type,
        data,
        captured_at: capturedAt,
        capture_source: source,
        location_status: locStatus,
        coarse_locality: coarseLoc,
        latitude: lat,
        longitude: lon,
        accuracy_m: acc,
        fileName: file.name,
      };
      if (onUpload) {
        await onUpload(payload);
      }
      setLocalPhoto(payload);
      onChange?.(payload);
    } catch {
      setError(tr("Could not attach the photo. You can retry or submit without it.", "फ़ोटो नहीं जुड़ सका। आप पुनः प्रयास कर सकते हैं या इसके बिना जमा कर सकते हैं।", "फोटो जोडता आला नाही. तुम्ही पुन्हा प्रयत्न करू शकता किंवा त्याशिवाय नोंदवू शकता."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2 rounded-lg border border-gov-border bg-slate-50/70 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <strong className="text-gov-navy">
            {tr("Before photo (optional)", "पहले की फ़ोटो (वैकल्पिक)", "आधीचा फोटो (ऐच्छिक)")}
          </strong>
          <p className="text-gov-muted">
            {tr(
              "Attach a JPEG or PNG photo of the issue (up to 2 MiB). Location and time are optional supporting metadata.",
              "समस्या की JPEG या PNG फ़ोटो जोड़ें (अधिकतम 2 MiB)। स्थान और समय वैकल्पिक सहायक जानकारी हैं।",
              "समस्येचा JPEG किंवा PNG फोटो जोडा (कमाल २ MiB). ठिकाण आणि वेळ ही ऐच्छिक सहाय्यक माहिती आहे.",
            )}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            ref={cameraRef}
            type="file"
            accept="image/jpeg,image/png"
            capture="environment"
            className="hidden"
            aria-label={tr("Take before photo", "पहले की फ़ोटो लें", "आधीचा फोटो काढा")}
            onChange={(e) => void handleFile(e.target.files?.[0], "camera")}
          />
          <input
            ref={uploadRef}
            type="file"
            accept="image/jpeg,image/png"
            className="hidden"
            aria-label={tr("Upload before photo", "पहले की फ़ोटो अपलोड करें", "आधीचा फोटो अपलोड करा")}
            onChange={(e) => void handleFile(e.target.files?.[0], "upload")}
          />
          <Button
            type="button"
            variant="secondary"
            disabled={busy || disabled}
            onClick={() => cameraRef.current?.click()}
          >
            <Camera size={14} />
            {tr("Take before photo", "फ़ोटो लें", "फोटो काढा")}
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={busy || disabled}
            onClick={() => uploadRef.current?.click()}
          >
            <Upload size={14} />
            {tr("Upload before photo", "फ़ोटो अपलोड करें", "फोटो अपलोड करा")}
          </Button>
        </div>
      </div>

      {!consentedLocation && (
        <label className="flex items-center gap-2 text-gov-muted">
          <input
            type="checkbox"
            checked={consentPhotoGps}
            onChange={(e) => setConsentPhotoGps(e.target.checked)}
          />
          <span>
            {tr(
              "Allow approximate device location when taking a before photo (optional; precise coordinates are restricted to authorized reviewers).",
              "फ़ोटो लेते समय अनुमानित स्थान साझा करने की अनुमति दें (सटीक निर्देशांक केवल अधिकृत समीक्षकों तक सीमित रहते हैं)।",
              "फोटो काढताना अंदाजे ठिकाण शेअर करण्याची परवानगी द्या (अचूक निर्देशांक फक्त अधिकृत तपासणीस यांनाच दिसतात).",
            )}
          </span>
        </label>
      )}

      {consentedLocation && !active && (
        <p className="text-gov-muted">
          {tr(
            "Your already-consented grievance location will be reused automatically.",
            "आपका पहले से स्वीकृत स्थान स्वतः उपयोग किया जाएगा।",
            "तुम्ही आधीच दिलेले ठिकाण आपोआप वापरले जाईल.",
          )}
        </p>
      )}

      {active && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-emerald-200 bg-emerald-50/70 px-2.5 py-1.5 text-emerald-900">
          <span>
            {active.fileName} ·{" "}
            {active.location_status === "reused"
              ? tr("Reused consented approximate location", "स्वीकृत अनुमानित स्थान उपयोग किया गया", "दिलेले अंदाजे ठिकाण वापरले")
              : active.location_status === "consented"
                ? tr("Approximate location attached", "अनुमानित स्थान जोड़ा गया", "अंदाजे ठिकाण जोडले")
                : tr("Uploaded without location/time verification", "स्थान/समय सत्यापन के बिना अपलोड किया गया", "ठिकाण/वेळ पडताळणीशिवाय अपलोड केले")}
          </span>
          {!onUpload && (
            <button
              type="button"
              className="inline-flex items-center gap-1 text-xs underline"
              onClick={() => {
                setLocalPhoto(null);
                onChange?.(null);
              }}
            >
              <X size={12} />
              {tr("Remove", "हटाएँ", "काढा")}
            </button>
          )}
        </div>
      )}

      {error && (
        <p role="alert" className="font-medium text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}
