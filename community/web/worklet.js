class MonoRecorder extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (channel) {
      const samples = Int16Array.from(channel, x => Math.round(Math.max(-1, Math.min(1, x)) * 32767));
      this.port.postMessage(samples, [samples.buffer]);
    }
    return true;
  }
}
registerProcessor("mono-recorder", MonoRecorder);
