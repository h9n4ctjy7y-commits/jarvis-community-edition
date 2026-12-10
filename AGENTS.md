# Repository instructions

Run `python -m unittest discover -s tests -v` from this repository. Use loopback fixtures for provider tests and synthetic speech or mocks for automated audio tests. Keep the core dependency-free, preserve explicit external-provider consent and use only fixed manually triggered application entries. Keep credentials, model binaries, audio and local status files outside Git. Update the README and test coverage when changing behavior.
