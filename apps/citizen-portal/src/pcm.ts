/** Encode a bounded microphone clip for the Windows offline recognizer. */
export async function monoWav(clip: Blob): Promise<Blob> {
  const context = new AudioContext();
  try {
    const audio = await context.decodeAudioData(await clip.arrayBuffer());
    const frames = Math.ceil(audio.duration * 16000);
    if (!frames || frames > 480000) throw new Error("Recording duration");
    const offline = new OfflineAudioContext(1, frames, 16000);
    const source = offline.createBufferSource();
    source.buffer = audio;
    source.connect(offline.destination);
    source.start();
    const samples = (await offline.startRendering()).getChannelData(0);
    const bytes = new ArrayBuffer(44 + frames * 2);
    const view = new DataView(bytes);
    const tag = (offset: number, value: string) => {
      for (let i = 0; i < value.length; i++) view.setUint8(offset+i,value.charCodeAt(i));
    };
    tag(0,"RIFF"); view.setUint32(4, bytes.byteLength-8,true); tag(8,"WAVE");
    tag(12,"fmt "); view.setUint32(16,16,true); view.setUint16(20,1,true);
    view.setUint16(22,1,true); view.setUint32(24,16000,true); view.setUint32(28,32000,true);
    view.setUint16(32,2,true); view.setUint16(34,16,true); tag(36,"data");
    view.setUint32(40,frames*2,true);
    samples.forEach((s,i) => view.setInt16(44+i*2,Math.round(Math.max(-1,Math.min(1,s))*(s<0?32768:32767)),true));
    return new Blob([bytes],{type:"audio/wav"});
  } finally {
    await context.close();
  }
}
