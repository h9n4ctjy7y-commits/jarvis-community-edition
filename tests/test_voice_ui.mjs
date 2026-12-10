import assert from "node:assert/strict";
import {test} from "node:test";
import {Microphone, hasWakeWord} from "../community/web/mic.js";

class Track {
  stopped = false;
  stop() { this.stopped = true; }
  addEventListener() {}
}

class AudioContextMock {
  sampleRate = 16000;
  state = "running";
  audioWorklet = {addModule: async () => {}};
  createMediaStreamSource() { return {connect: () => ({connect() {}})}; }
  async resume() {}
  async close() { this.state = "closed"; }
}

function microphone(results = []) {
  const track = new Track();
  const events = [];
  const stream = {getTracks: () => [track], getAudioTracks: () => [track]};
  Object.defineProperty(globalThis, "navigator", {configurable: true, value: {
    mediaDevices: {getUserMedia: async () => stream}
  }});
  globalThis.AudioContext = AudioContextMock;
  let port;
  globalThis.AudioWorkletNode = class { constructor() { port = this.port = {}; } };
  const mic = new Microphone({
    decode: async (samples, language, signal) => {
      events.push(["decode", samples.length, language, signal.aborted]);
      return results.shift();
    },
    status: (text, running) => events.push(["status", text, running]),
    draft: text => events.push(["draft", text]),
    error: message => events.push(["error", message]),
    detected: () => events.push(["detected"])
  });
  return {track, stream, events, mic, samples: length => port.onmessage({data: new Int16Array(length)})};
}

test("wake matcher uses a whole word", () => {
  assert(hasWakeWord("Hey, JARVIS."));
  assert(!hasWakeWord("Jarvison"));
  assert(!hasWakeWord("prefixjarvis"));
  assert(!hasWakeWord("Hallo"));
});

test("wake activation, dictation and microphone release", async () => {
  const {mic, events, track, samples} = microphone(["noise", "Jarvis", "Ein Entwurf"]);
  await mic.start(true, "", "de");
  assert(events.some(event => event[1]?.includes?.("listening")));
  await samples(64000);
  assert(!events.some(event => event[0] === "detected"));
  await samples(64000);
  assert(events.some(event => event[0] === "detected"));
  await samples(96000);
  assert(track.stopped);
  assert.deepEqual(events.filter(event => event[0] === "draft"), [["draft", "Ein Entwurf"]]);
  assert(events.some(event => event[1] === "Microphone off · transcribing"));
});

test("stop during permission request releases late stream", async () => {
  const {mic, stream, track} = microphone();
  let resolvePermission;
  navigator.mediaDevices.getUserMedia = () => new Promise(resolve => { resolvePermission = resolve; });
  const start = mic.start(true, "", "en");
  mic.stop();
  resolvePermission(stream);
  await start;
  assert(track.stopped);
  assert.equal(mic.active, undefined);
});

test("manual microphone can stop before transcription", async () => {
  const {mic, events, track, samples} = microphone();
  await mic.start(false, "", "en");
  mic.stop();
  await samples(96000);
  assert(track.stopped);
  assert(!events.some(event => event[0] === "decode"));
  assert.deepEqual(events.at(-1), ["status", "Microphone off", false]);
});

test("spoken replies choose only local voices and can cancel", async () => {
  const voices = [
    {name: "Local", voiceURI: "local", lang: "en", localService: true},
    {name: "Remote", voiceURI: "remote", lang: "en", localService: false}
  ];
  const fields = new Map();
  function element() {
    return {options: [], value: "", listeners: {},
      addEventListener(name, callback) { this.listeners[name] = callback; },
      append(...items) { this.options.push(...items); },
      replaceChildren(...items) { this.options = items; this.value = items[0]?.value || ""; },
      querySelectorAll: () => [],
      remove() {},
      get scrollHeight() { return 0; }
    };
  }
  globalThis.Option = class { constructor(text, value) { Object.assign(this, {text, value}); } };
  globalThis.location = {hash: "#test"};
  globalThis.history = {replaceState() {}};
  globalThis.document = {getElementById(id) {
    if (!fields.has(id)) fields.set(id, element());
    return fields.get(id);
  }, createElement: element};
  const calls = [];
  globalThis.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  globalThis.window = {addEventListener() {}, speechSynthesis: {
    getVoices: () => voices, addEventListener() {},
    cancel() { calls.push("cancel"); },
    speak(utterance) { calls.push(utterance); }
  }};
  globalThis.fetch = async path => ({ok: true, json: async () => ({result: path.endsWith("apps") ? [] : "Demo reply"})});
  Object.defineProperty(globalThis, "navigator", {configurable: true, value: {}});
  await import("../community/web/app.js");
  assert.deepEqual(fields.get("voices").options.map(option => option.value), ["local"]);
  fields.get("tts").checked = true;
  fields.get("draft").value = "Hello";
  document.getElementById("volume").value = ".5";
  await fields.get("compose").onsubmit({preventDefault() {}});
  assert.equal(calls.at(-1).text, "Demo reply");
  assert.equal(calls.at(-1).volume, .5);
  assert.equal(calls.at(-1).voice, voices[0]);
  fields.get("silence").onclick();
  assert.equal(calls.at(-1), "cancel");
});
