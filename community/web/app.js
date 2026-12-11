import {Microphone} from "./mic.js";

const el = id => document.getElementById(id);
const token = location.hash.slice(1);
history.replaceState(null, "", "/");
const status = message => { el("status").textContent = message; };
const session = new AbortController();
const turns = [];
const historyLimit = 20;
const requestLimit = 800_000; // Matches the local server's JSON body limit.
const encoder = new TextEncoder();
let revision = 0;

async function api(action, data = {}, signal = session.signal) {
  let response;
  try {
    response = await fetch(`/api/${action}`, {
      method: "POST", headers: {"Content-Type": "application/json", "X-Session": token},
      body: JSON.stringify(data), signal
    });
  } catch {
    throw new Error("Local server unavailable or request stopped.");
  }
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error);
  return payload.result;
}

function external() {
  try {
    return !["localhost", "127.0.0.1", "[::1]"].includes(new URL(el("url").value).hostname);
  } catch { return false; }
}

function config() {
  return {provider: el("provider").value, url: el("url").value, model: el("model").value,
    key: el("key").value, consent: el("consent").checked};
}

function chatRequest(settings, message) {
  const messages = settings.provider === "demo" ? [message] : [...turns, message];
  const request = {config: settings, messages};
  while (messages.length > 1 && encoder.encode(JSON.stringify(request)).length > requestLimit) {
    messages.splice(0, 2);
  }
  return request;
}

function resetConversation() {
  revision++;
  turns.length = 0;
  el("log").querySelectorAll("article").forEach(article => article.remove());
  el("empty").hidden = false;
}

function connectionChanged() {
  el("consent").checked = false;
  el("shareLabel").hidden = !external();
  resetConversation();
}

el("provider").addEventListener("change", () => {
  const provider = el("provider").value;
  el("connection").hidden = provider === "demo";
  el("keyLabel").hidden = provider !== "compatible";
  el("key").value = "";
  el("url").value = provider === "ollama" ? "http://127.0.0.1:11434" : "";
  el("model").value = "";
  el("mode").textContent = el("provider").selectedOptions[0].textContent;
  connectionChanged();
  status("Ready");
});
el("url").addEventListener("input", () => {
  el("key").value = "";
  connectionChanged();
});
for (const id of ["model", "key"]) el(id).addEventListener("input", connectionChanged);
el("check").addEventListener("click", async () => {
  const button = el("check");
  const expected = revision;
  button.disabled = true;
  status("Checking model…");
  try {
    const reply = await api("check", {config: config()});
    if (expected === revision) status(reply);
  } catch (error) {
    if (expected === revision) status(error.message);
  } finally { button.disabled = false; }
});

function append(role, text) {
  el("empty").hidden = true;
  const article = document.createElement("article");
  const label = document.createElement("b");
  label.textContent = role;
  const paragraph = document.createElement("p");
  paragraph.textContent = text;
  article.append(label, paragraph);
  el("log").append(article);
  el("log").scrollTop = el("log").scrollHeight;
  return article;
}

const synth = window.speechSynthesis;
let localVoices = [];
function refreshVoices() {
  const previous = el("voices").value;
  localVoices = (synth?.getVoices() ?? []).filter(voice => voice.localService);
  el("voices").replaceChildren(...localVoices.map(voice => new Option(voice.name, voice.voiceURI)));
  if (localVoices.some(voice => voice.voiceURI === previous)) el("voices").value = previous;
  el("tts").disabled = !localVoices.length;
  el("silence").disabled = !localVoices.length;
  if (!localVoices.length) {
    el("tts").checked = false;
    el("voices").append(new Option("No local voices available", ""));
  }
}
function speak(text) {
  if (!el("tts").checked) return;
  const voice = localVoices.find(item => item.voiceURI === el("voices").value);
  if (!voice) return;
  try {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.volume = Number(el("volume").value);
    utterance.onerror = ({error}) => {
      if (!["canceled", "interrupted"].includes(error)) status("Local voice output failed.");
    };
    synth.cancel();
    synth.speak(utterance);
  } catch {
    status("Reply ready. Local voice output failed.");
  }
}
refreshVoices();
synth?.addEventListener("voiceschanged", refreshVoices);
el("silence").onclick = () => synth?.cancel();
el("tts").onchange = () => { if (!el("tts").checked) synth?.cancel(); };

const mic = new Microphone({
  decode(samples, language, signal) {
    const bytes = new Uint8Array(samples.length * 2);
    const view = new DataView(bytes.buffer);
    samples.forEach((value, i) => view.setInt16(i * 2, value, true));
    let binary = "";
    for (const byte of bytes) binary += String.fromCharCode(byte);
    return api("voice", {audio: btoa(binary), language}, signal);
  },
  status(message, running) {
    el("micStatus").textContent = message;
    el("mic").textContent = running ? "Stop microphone" : "Dictate";
    if (!running) el("wake").checked = false;
  },
  draft(text) {
    if (text) {
      el("draft").value = [el("draft").value, text].filter(Boolean).join(" ").slice(0, 12000);
      el("draft").focus();
    }
    status(text ? "Review the draft before sending." : "No speech detected.");
  },
  detected() { status("Wake word heard. Speak now."); },
  error: status
});

async function listDevices() {
  const picked = el("device").value;
  const devices = await navigator.mediaDevices?.enumerateDevices().catch(() => []);
  el("device").replaceChildren(new Option("System default", ""), ...(devices || [])
    .filter(device => device.kind === "audioinput" && device.deviceId)
    .map((device, index) => new Option(device.label || `Microphone ${index + 1}`, device.deviceId)));
  if (Array.from(el("device").options).some(option => option.value === picked)) el("device").value = picked;
}
async function record(wake) {
  const pending = mic.start(wake, el("device").value, el("language").value);
  el("wake").checked = wake;
  await pending;
  await listDevices();
}
el("mic").onclick = () => mic.active ? mic.stop() : record(false);
el("wake").onchange = () => el("wake").checked ? record(true) : mic.stop();
for (const id of ["language", "device"]) el(id).onchange = () => mic.stop();
navigator.mediaDevices?.addEventListener("devicechange", listDevices);
listDevices();
el("compose").onsubmit = async event => {
  event.preventDefault();
  const draft = el("draft");
  const button = el("send");
  if (button.disabled) return;
  const text = draft.value.trim();
  if (!text) return status("Enter a message.");
  mic.stop();
  const current = revision;
  const message = {role: "user", content: text};
  const item = append("You", text);
  draft.value = "";
  button.disabled = true;
  status("Waiting for a reply…");
  try {
    const reply = await api("chat", chatRequest(config(), message));
    if (current !== revision) return;
    turns.push(message, {role: "assistant", content: reply});
    append("Assistant", reply);
    if (turns.length > historyLimit) {
      turns.splice(0, 2);
      const articles = el("log").querySelectorAll("article");
      articles[0].remove();
      articles[1].remove();
    }
    status("Reply ready");
    speak(reply);
  } catch (error) {
    if (current !== revision) return;
    item.remove();
    el("empty").hidden = Boolean(turns.length);
    if (!draft.value) draft.value = text;
    status(error.message);
  } finally { button.disabled = false; }
};
el("draft").onkeydown = event => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    el("compose").requestSubmit();
  }
};
api("apps").then(names => {
  if (!names.length) el("apps").textContent = "No supported applications detected.";
  for (const name of names) {
    const button = document.createElement("button");
    button.textContent = name;
    button.onclick = async () => {
      button.disabled = true;
      try { status(await api("open", {name})); }
      catch (error) { status(error.message); }
      finally { button.disabled = false; }
    };
    el("apps").append(button);
  }
}).catch(error => status(error.message));

function cleanup() {
  mic.stop();
  synth?.cancel();
  el("key").value = "";
  el("draft").value = "";
  resetConversation();
  session.abort();
}
window.addEventListener("pagehide", cleanup);
el("quit").onclick = async () => {
  mic.stop();
  synth?.cancel();
  try {
    await api("quit");
    cleanup();
    document.querySelectorAll("input,button,textarea,select").forEach(control => { control.disabled = true; });
    status("Session ended. You can close this tab.");
  } catch (error) { status(error.message); }
};
