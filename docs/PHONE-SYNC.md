# Phone sync with Syncthing

1. Install a compatible Syncthing client on Windows and the phone.
2. Pair the two devices using their device IDs. Never publish those IDs or Syncthing certificate/private-key files.
3. On the phone, create/share a folder containing exported recorder files.
4. On the PC, accept it with the path `<Voice Desk install directory>\incoming` and consider **Receive Only** mode.
5. Exclude temporary files if your phone client does not already use atomic transfers.

The devices do not need to be on the same Wi-Fi; global discovery and relays can connect them over the internet. Both devices must be awake, their Syncthing clients active, and network access available. Files queue locally while the other device is unavailable.

Recorder formats such as standard-quality AAC/M4A are usually much smaller than uncompressed WAV and are appropriate for speech.
