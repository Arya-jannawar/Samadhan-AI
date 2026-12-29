import { useEffect, useRef } from "react";
import { Mic, Pause, Play, X } from "lucide-react";
import type { Locale } from "./contracts";
import "./recording.css";

const labels = {
  en: ["Listening…", "Paused", "Pause recording", "Resume recording"],
  hi: ["सुन रहे हैं…", "रिकॉर्डिंग रुकी है", "विराम दें", "रिकॉर्डिंग जारी रखें"],
  mr: ["ऐकत आहे…", "ध्वनिमुद्रण थांबवले आहे", "विराम द्या", "ध्वनिमुद्रण पुढे सुरू करा"],
};

// Measure the same stream as the recorder, without playing it through the speakers.
function Waveform({
  stream,
  paused,
}: {
  stream: MediaStream;
  paused: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const element = canvas.current;
    if (!element || !window.AudioContext || paused) return;
    const paint = element.getContext("2d");
    if (!paint) return;
    let context: AudioContext | undefined;
    let frame = 0;
    try {
      context = new AudioContext();
      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      const levels = new Float32Array(60);
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
      paint.strokeStyle = "#336bff";
      paint.lineCap = "round";
      paint.lineWidth = 9;
      let last = 0;
      const draw = (time: number) => {
        frame = requestAnimationFrame(draw);
        if (time - last < (reduced.matches ? 250 : 45)) return;
        last = time;
        analyser.getFloatTimeDomainData(samples);
        let peak = 0;
        for (const value of samples) peak = Math.max(peak, Math.abs(value));
        levels.copyWithin(0, 1);
        levels[levels.length - 1] = Math.min(1, Math.sqrt(peak * 2));
        paint.clearRect(0, 0, 1200, 96);
        paint.beginPath();
        levels.forEach((level, i) => {
          const height = 4 + 37 * level;
          paint.moveTo(i * 20 + 10, 48 - height);
          paint.lineTo(i * 20 + 10, 48 + height);
        });
        paint.stroke();
      };
      frame = requestAnimationFrame(draw);
    } catch {
      // Browsers without Web Audio can still capture a clip with MediaRecorder.
    }
    return () => {
      cancelAnimationFrame(frame);
      void context?.close();
    };
  }, [stream, paused]);
  return <canvas ref={canvas} width={1200} height={96} aria-hidden="true" />;
}

export function RecordingDialog({
  language,
  stream,
  paused,
  seconds,
  toggle,
  stop,
  discard,
  copy,
}: {
  language: Locale;
  stream: MediaStream;
  paused: boolean;
  seconds: number;
  toggle: () => void;
  stop: () => void;
  discard: () => void;
  copy: string[];
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [listening, pausedLabel, pause, resume] = labels[language];
  useEffect(() => {
    const dialog = ref.current!;
    if (!dialog.showModal) {
      dialog.open = true;
      return;
    }
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      className="recording-dialog"
      ref={ref}
      aria-label={copy[0]}
      onCancel={(event) => {
        event.preventDefault();
        discard();
      }}
      data-paused={paused}
    >
      <h2 role="status">{paused ? pausedLabel : listening}</h2>
      <div className="listening-orb" aria-hidden="true" />
      <Waveform stream={stream} paused={paused} />
      <div className="recording-controls">
        <button
          type="button"
          onClick={toggle}
          aria-label={paused ? resume : pause}
          title={paused ? resume : pause}
        >
          {paused ? <Play /> : <Pause />}
        </button>
        <button
          type="button"
          className="finish-recording"
          onClick={stop}
          title={copy[3]}
        >
          <Mic />
          <span className="sr-only">{copy[3]}</span>
        </button>
        <button
          type="button"
          className="cancel-recording"
          onClick={discard}
          title={copy[4]}
        >
          <X />
          <span className="sr-only">{copy[4]}</span>
        </button>
      </div>
      <p>
        <span>
          {copy[10]} {seconds} s
        </span>{" "}
        / 30 s
      </p>
    </dialog>
  );
}
