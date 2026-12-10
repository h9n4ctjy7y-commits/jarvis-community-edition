# Dependency notices

The project ships Python source and standard HTML, CSS and JavaScript. Python, the browser, operating system voices and Ollama are installed by the user under their respective terms. No Python interpreter, browser font, voice, Ollama distribution or model is bundled.

The optional voice extra installs [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) and [NumPy](https://numpy.org/doc/stable/license.html) (BSD-3-Clause). Faster-Whisper uses [CTranslate2](https://github.com/OpenNMT/CTranslate2) (MIT), [Hugging Face Hub](https://github.com/huggingface/huggingface_hub) and [Tokenizers](https://github.com/huggingface/tokenizers) (Apache-2.0), [ONNX Runtime](https://github.com/microsoft/onnxruntime) (MIT) and [PyAV](https://github.com/PyAV-Org/PyAV) (BSD-3-Clause). Wheels may carry further notices for bundled native libraries. Review the installed distribution metadata and wheel notices before redistribution. The project distributes source and installation instructions.

Users obtain model weights separately. Check each model card and applicable license. The wake word uses the same local recognizer as dictation. It requires no additional weights or training data.
