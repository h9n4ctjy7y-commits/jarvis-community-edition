# JARVIS Community Edition

A local-first voice assistant with a browser interface. Try the offline text demo immediately or connect Ollama or an OpenAI-compatible server for model-generated replies. Local dictation, wake-word detection and spoken replies are optional. The demo and core require no subscription, API key or model download.

![JARVIS Community Edition running the offline demo, with the conversation and voice settings visible](docs/demo.png)

## Install and start

Download `jarvis-community-v0.1.0.zip` from the release and extract it to a folder you can write to. Install **Python 3.11–3.13** and set a default desktop browser. On Windows, enable the option to add Python to PATH when installing it. [Download v0.1.0](https://github.com/h9n4ctjy7y-commits/jarvis-community-edition/releases/tag/v0.1.0) · [Download Python](https://www.python.org/downloads/)

- **Windows** — Double-click `install.bat`, wait for “Installation ready” and double-click `start.bat`. From PowerShell in the extracted folder, use `.\install.bat` and `.\start.bat`.
- **Linux or macOS** — Open a terminal in the extracted folder and run the following. On some Linux distributions the `venv` module is packaged separately.

  ```sh
  python3 -m venv .venv
  .venv/bin/python -m community
  ```

The core has zero third-party Python dependencies. The optional voice extension is installed separately. To install as a Python package, run `python -m pip install .` inside the environment. This requires access to the build dependencies.

The app opens your default browser. In **Offline demo**, type a message and choose **Send message** for a deterministic reply. For a terminal-only check, run `python -m community --demo-check` with the environment's Python. Select **End session** or press Ctrl+C in the terminal when done.

The package and offline demo are tested in CI on Windows, Ubuntu and macOS. For dictation, use a current desktop Chromium-based browser with microphone permission and AudioWorklet support. Microphone and speaker compatibility on physical devices is still being characterized.

## Connect a model

| Provider | Setup |
| --- | --- |
| Ollama | Start [Ollama](https://ollama.com/) yourself. Select **Ollama**, keep the default loopback address for a typical install, enter an installed local model from `ollama list` and choose **Check model**. Install your chosen model explicitly if needed. |
| Compatible API | Select **Compatible API** and enter a base URL such as `http://127.0.0.1:8000/v1`, a model name and an optional API key. Model checks use `GET /models`. Chat uses `POST /chat/completions`. Servers with chat support and no model list can still answer chat. |

External servers require HTTPS and explicit sharing consent. **Check model** contacts the selected server and sends an optional bearer key without sending chat. **Send message** also sends the current message and recent conversation turns. Check the provider's data handling and pricing before connecting. For offline Ollama, set `OLLAMA_NO_CLOUD=1` for the Ollama process and restart it. [Ollama FAQ](https://docs.ollama.com/faq)

## Voice setup

1. Install the optional extension with `.venv\Scripts\python.exe -m pip install ".[voice]"` on Windows, or `.venv/bin/python -m pip install '.[voice]'` on Linux or macOS. This installs packages. Model files are managed separately.
2. Obtain a licensed [Faster-Whisper model](https://github.com/SYSTRAN/faster-whisper#model-conversion) converted for CTranslate2. For English and German, use a multilingual model. Keep `model.bin`, `config.json` and `tokenizer.json` in the same model folder. For example, use the [multilingual tiny model](https://huggingface.co/Systran/faster-whisper-tiny) for a smaller download.
3. Set `JARVIS_WHISPER_DIR` to that folder's absolute path before launching. In PowerShell, use `$env:JARVIS_WHISPER_DIR = (Resolve-Path .\models\tiny).Path` if you put it there. In a POSIX shell, use `export JARVIS_WHISPER_DIR="$PWD/models/tiny"` for the same layout.
4. Pick English or German under **Voice input**, click **Dictate** and grant microphone access. The default device is available immediately. Once permission is granted, other microphones appear in the selector. A six-second recording becomes an editable draft.

### Wake word

Enable **Listen for “Jarvis”** under **Voice input**. The browser shows a microphone indicator and the page displays the capture status. The app transcribes short windows locally. Say “Jarvis”, wait for the recording status, then dictate. Stop with the microphone button or the checkbox. A slow CPU, a split word across windows or background noise may delay or prevent activation. A recognized phrase opens dictation for a single draft. Audio stays in RAM and the draft requires a separate Send action.

### Spoken replies

Enable **Read replies aloud**, choose an installed local voice and set the volume. **Stop speaking** cancels playback. The browser lists only voices it reports as local. If the list is empty, text chat remains available. Use a browser with local speech synthesis and install an operating system voice for the desired language.

### Open applications

Choose an available Calculator or Text editor from **Applications**. Entries are fixed executable paths checked at runtime. The list depends on your operating system and installed programs. Application buttons are available only in a non-elevated session. Chat replies never trigger launches.

## Architecture and privacy

Python serves the UI on a temporary loopback port. A random session token and origin and host checks guard the local JSON endpoints. The browser keeps drafts and up to ten recent exchanges in memory. Provider requests include fewer exchanges if needed to fit the request limit. Requests have timeouts, bounded responses and a single configured destination. Whisper runs on CPU and receives audio only over loopback. Browser synthesis uses voices the browser reports as local.

Chat, connection settings and optional API keys are session-only. The app has no telemetry, conversation archive or model downloads. The browser and operating system may have independent diagnostics or privacy settings. External providers can retain the chat and credentials you send according to their own terms.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Browser tab says the session expired | Restart the launcher. Each launch creates a fresh session link. |
| No browser opened | Set a default desktop browser in the operating system and run the launcher again. |
| No reply or model missing | Verify the address and exact model name. Start the server and choose **Check model**. |
| Provider times out | Try a smaller model or check connectivity, TLS and server health. |
| Mic works elsewhere but dictation fails | Permit microphone access for the app, select the device, install the voice extension and verify the model directory. |
| Wake word starts late | Wait for the recording indicator before speaking. Manual **Dictate** is available. |
| No voices or programs listed | The browser or operating system may lack a supported local voice or fixed-path program. |

## Development

Run `python -m unittest discover -s tests -v`. With Node.js 22 or later, run `node --test tests/test_voice_ui.mjs` for the microphone and synthesis interfaces. These tests use simulated providers and audio interfaces. See [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Roadmap](ROADMAP.md), [Changelog](CHANGELOG.md) and [Dependency notices](docs/DEPENDENCIES.md).

MIT-licensed project source. See [LICENSE](LICENSE). The project uses its own UI and has no affiliation with Marvel.
