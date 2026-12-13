# Security and privacy

Report security problems privately to the repository owner rather than opening a public issue containing logs or recordings.

Audio, transcripts, summaries, model caches, logs, queue state, Hugging Face tokens, and Syncthing keys are local data and must not be committed. Run `git status` and a secret scanner before every public release. Bind Ollama and management interfaces to loopback unless remote access is intentionally secured.

URL import accepts only public HTTP(S) addresses and rejects direct localhost/private IP targets. Playlist and DRM downloading are outside the project scope. `cookies_from_browser` is disabled by default; enabling it grants yt-dlp access to a browser credential store and should only be used for media the user is authorized to access.
