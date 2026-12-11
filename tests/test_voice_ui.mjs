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

function browser() {
  const fields = new Map();
  function element(tag = "") {
    return {tag, options: [], value: "", listeners: {}, children: [],
      addEventListener(name, callback) { this.listeners[name] = callback; },
      append(...items) {
        this.options.push(...items);
        for (const item of items) {
          item.parent = this;
          this.children.push(item);
        }
      },
      replaceChildren(...items) { this.options = items; this.value = items[0]?.value || ""; },
      querySelectorAll(tagName) { return this.children.filter(item => item.tag === tagName); },
      remove() { this.parent.children = this.parent.children.filter(item => item !== this); },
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
  globalThis.window = {addEventListener() {}};
  Object.defineProperty(globalThis, "navigator", {configurable: true, value: {}});
  return id => document.getElementById(id);
}

test("spoken replies choose only local voices, can cancel and preserve chat on playback failure", async () => {
  const field = browser();
  const voices = [
    {name: "Local", voiceURI: "local", lang: "en", localService: true},
    {name: "Remote", voiceURI: "remote", lang: "en", localService: false}
  ];
  const calls = [];
  globalThis.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  window.speechSynthesis = {
    getVoices: () => voices, addEventListener() {},
    cancel() { calls.push("cancel"); },
    speak(utterance) { calls.push(utterance); }
  };
  globalThis.fetch = async path => ({ok: true, json: async () => ({result: path.endsWith("apps") ? [] : "Demo reply"})});
  await import("../community/web/app.js");
  assert.deepEqual(field("voices").options.map(option => option.value), ["local"]);
  field("tts").checked = true;
  field("draft").value = "Hello";
  field("volume").value = ".5";
  await field("compose").onsubmit({preventDefault() {}});
  assert.equal(calls.at(-1).text, "Demo reply");
  assert.equal(calls.at(-1).volume, .5);
  assert.equal(calls.at(-1).voice, voices[0]);
  field("silence").onclick();
  assert.equal(calls.at(-1), "cancel");
  window.speechSynthesis.speak = () => { throw new Error("Audio output unavailable"); };
  field("draft").value = "Second message";
  await field("compose").onsubmit({preventDefault() {}});
  assert.equal(field("draft").value, "");
  assert.equal(field("log").querySelectorAll("article").length, 4);
  assert.match(field("status").textContent, /Reply ready/);
});

test("long conversations keep complete recent turns within the request and view limits", async () => {
  const field = browser();
  let request;
  let bodySize;
  globalThis.fetch = async (path, {body}) => {
    if (path.endsWith("apps")) return {ok: true, json: async () => ({result: []})};
    request = JSON.parse(body);
    bodySize = Buffer.byteLength(body);
    return {ok: true, json: async () => ({result: "😀".repeat(12000)})};
  };
  await import("../community/web/app.js?long-conversation");
  field("provider").value = "compatible";
  for (let turn = 0; turn <= 10; turn++) {
    field("draft").value = `${turn}${"語".repeat(11998)}`;
    await field("compose").onsubmit({preventDefault() {}});
  }
  assert(bodySize <= 800000);
  assert.equal(request.messages.length, 19);
  assert.match(request.messages[0].content, /^1語/);
  assert.deepEqual(request.messages.map(item => item.role), Array.from({length: 19}, (_, i) =>
    i % 2 === 0 ? "user" : "assistant"));
  assert.equal(field("log").querySelectorAll("article").length, 20);
});
