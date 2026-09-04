# Security and privacy

Report security problems privately to the repository owner rather than opening a public issue containing logs or recordings.

Audio, transcripts, summaries, model caches, logs, queue state, Hugging Face tokens, and Syncthing keys are local data and must not be committed. Run `git status` and a secret scanner before every public release. Bind Ollama and management interfaces to loopback unless remote access is intentionally secured.
