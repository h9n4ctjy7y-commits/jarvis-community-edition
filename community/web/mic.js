export function hasWakeWord(text) {
  return /(?:^|[^\p{L}\p{N}])jarvis(?:$|[^\p{L}\p{N}])/iu.test(text);
}

export class Microphone {
  constructor({decode, status, draft, detected, error}) {
    Object.assign(this, {decode, status, draft, detected, error});
    this.generation = 0;
  }

  stop() {
    this.generation++;
    const active = this.active;
    this.active = undefined;
    if (active) {
      this.release(active);
      active.abort.abort();
    }
    this.status("Microphone off", false);
  }

  release(active) {
    active.stream?.getTracks().forEach(track => track.stop());
    if (active.context && active.context.state !== "closed") {
      active.context.close().catch(() => {});
    }
  }

  async start(wake, deviceId, language) {
    this.stop();
    const generation = this.generation;
    const active = {abort: new AbortController()};
    this.active = active;
    const current = () => generation === this.generation;
    try {
      this.status("Waiting for microphone permission", true);
      active.stream = await navigator.mediaDevices.getUserMedia({
        audio: deviceId ? {deviceId: {exact: deviceId}} : true
      });
      if (!current()) return this.release(active);
      active.context = new AudioContext({sampleRate: 16000});
      if (active.context.sampleRate !== 16000) throw new Error("16 kHz capture unavailable.");
      await active.context.audioWorklet.addModule("/worklet.js");
      if (!current()) return;
      const recorder = new AudioWorkletNode(active.context, "mono-recorder");
      active.context.createMediaStreamSource(active.stream).connect(recorder).connect(active.context.destination);
      active.stream.getAudioTracks().forEach(track => track.addEventListener("ended", () => {
        if (current()) {
          this.stop();
          this.error("Microphone disconnected.");
        }
      }));
      await active.context.resume();
      if (!current()) return;
      let state = wake ? "wake" : "dictate";
      let samples = new Int16Array(state === "wake" ? 64000 : 96000);
      let offset = 0;
      const indicate = () => this.status(state === "wake" ? "Microphone on · listening for Jarvis" :
        "Microphone on · recording for 6 seconds", true);
      indicate();
      recorder.port.onmessage = async ({data}) => {
        if (!current() || offset === samples.length) return;
        const chunk = data.subarray(0, samples.length - offset);
        samples.set(chunk, offset);
        offset += chunk.length;
        if (offset !== samples.length) return;
        const wasWake = state === "wake";
        if (!wasWake) this.release(active);
        this.status(wasWake ? "Microphone on · checking for Jarvis" : "Microphone off · transcribing", true);
        try {
          const text = await this.decode(samples, language, active.abort.signal);
          if (!current()) return;
          if (!wasWake) {
            this.stop();
            this.draft(text);
            return;
          }
          if (hasWakeWord(text)) {
            state = "dictate";
            this.detected();
          }
          samples = new Int16Array(state === "wake" ? 64000 : 96000);
          offset = 0;
          indicate();
        } catch (error) {
          if (!current()) return;
          this.stop();
          this.error(error.message);
        }
      };
    } catch {
      if (!current()) return;
      this.stop();
      this.error("Microphone unavailable. Check browser permission and the selected device.");
    }
  }
}
