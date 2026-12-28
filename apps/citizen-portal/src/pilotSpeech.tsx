import { pilotStatements, type PilotLanguage } from "../../../packages/ui/pilotFixtures";
import { useState } from "react";
import { z } from "zod";
import { api } from "./api";

const response = z.object({
  task: z.literal("speech"), transcript: z.string().min(1).max(2000),
  measurement: z.object({cold_process_ms:z.number().nonnegative()}),
});

export function PilotSpeech() {
  const [text,setText]=useState(""), [status,setStatus]=useState(""), [busy,setBusy]=useState(false);
  const [language,setLanguage]=useState<PilotLanguage>("en");
  async function transcribe() {
    setBusy(true); setText(""); setStatus("Transcribing the approved recording locally…");
    try {
      const r=await api("/local-model-pilot/speech",response,{method:"POST",
        body:{fixture:"approved-pipe-sentence",consent:"explicit",language}});
      setText(r.transcript);
      setStatus(`Whisper completed in ${(r.measurement.cold_process_ms/1000).toFixed(1)} seconds including model loading.`);
    } catch {setStatus("Transcription is unavailable. You can still type in the grievance form.");}
    finally {setBusy(false);}
  }
  return <section className="space-y-3 rounded-xl border border-gov-border p-5">
    <h2 className="font-semibold">Local speech demonstration</h2>
    <p>Use the approved synthesized recording of “{pilotStatements[language]}”. Your microphone stays off.</p>
    <label>Fixture language <select value={language} disabled={busy} onChange={e=>{setLanguage(e.target.value as PilotLanguage);setText("");setStatus("");}}>
      <option value="en">English</option><option value="hi">हिन्दी</option><option value="mr">मराठी</option><option value="mixed">Hindi + English</option>
    </select></label>
    <button type="button" className="underline" disabled={busy} onClick={transcribe}>Transcribe the fictional recording</button>
    <p role="status">{status}</p>
    {text !== "" && <label>Editable demonstration transcript<textarea defaultValue={text} className="block w-full" /></label>}
  </section>;
}
