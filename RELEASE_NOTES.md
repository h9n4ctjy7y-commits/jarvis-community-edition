# JARVIS Community Edition v0.1.0

The first release includes an offline text demo, Ollama and OpenAI-compatible chat, optional local Whisper dictation in English and German, and a transcription-based “Jarvis” wake word. The browser can read replies using its installed local voices. Calculator and editor buttons open fixed applications when supported by the operating system.

Download and extract `jarvis-community-v0.1.0.zip`. Use Python 3.11–3.13. On Windows, run `install.bat` and then `start.bat`. On Linux and macOS, follow the terminal steps in the installation guide. The offline demo runs without a model or API key. Voice input requires separate dependencies and a local model. [Installation guide](https://github.com/h9n4ctjy7y-commits/jarvis-community-edition#install-and-start)

CI checks package installation and the offline demo on Windows, Ubuntu and macOS. Provider tests use loopback fixtures, and automated speech checks use mocks or synthetic input. Real microphone and speaker compatibility and wake-word accuracy depend on your setup. The project is distributed under the MIT license. [Known limitations](https://github.com/h9n4ctjy7y-commits/jarvis-community-edition#troubleshooting)
