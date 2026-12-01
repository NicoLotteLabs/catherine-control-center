# Catherine Control Center

**Local-first desktop administration for Catherine IA** | Windows / Python / Tkinter / SQLite / Ollama.

Early public beta **v1.4.0** by NicoLotte Labs. French interface; French telephone numbers (+33) only in this version.

## Features
- PIN-protected Windows dashboard (15-minute session), contacts, roles and granular permissions.
- Editable automatic SMS reply and cooldown; incoming SMS and call journals via Android ADB. Call history filters: incoming, outgoing, missed/refused; 1, 2, 7 or 30 days.
- Delegated SMS to authorized contacts, sender-bound confirmation and replay protection.
- Gmail read-only integration with incoming, sent, unread and draft views (up to 50 messages per search); triage, editable draft template and signature; no automatic mail sending.
- Shared SQLite instructions and administrative audit trail; Ollama local inference, optional push-to-talk voice.

## Install on Windows
Install Python 3.12 and (optionally) Ollama and Android platform-tools. From PowerShell in the cloned folder:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item local-config.example.json local-config.json
.\.venv\Scripts\python.exe setup_local.py
.\.venv\Scripts\python.exe catherine_control_center.py
```
Choose your own owner PIN on first unlock. The owner contact is protected. No default PIN, contact data or credentials are provided. Start with the panel only.

For local AI: install Ollama and run `ollama pull qwen3:1.7b` (or configure a compatible model in local-config.json).
For Gmail: set support_email to your own account, create a Google OAuth desktop client, then run `python google_local.py authorize gmail` using the virtual environment. Select your private client JSON. The token is protected by Windows DPAPI.
For Android: install ADB, authorize your own handset, set adb_path and adb_serial in local-config.json. Read-only journals can then be checked. **Live SMS is disabled by default.** Only enable enable_live_sms after verifying contacts, UI compatibility and your own reply address. The SMS implementation expects a compatible Android messaging UI and checks the recipient and text before sending; it is not universal. Start `python catherine_sms_service.py` explicitly. Default polling: 30 minutes. Quotas apply. No automated voice calls.
For optional voice: install requirements-voice.txt; populate speech-models/whisper with the faster-whisper base model cache before using the microphone. Launch `python catherine_voice.py`. Speech and hardware features depend on local devices.

## Public vs laboratory edition
The public v1.4.0 update ports the communication journals onto the existing public codebase. Laboratory-only startup notifications, Gmail write credentials, live voice-call routing and experimental learning/supervision are not bundled.

## Security / limitations
SMS caller-number authorization is not strong authentication; do not grant access to sensitive mail or journals unless appropriate. The PIN is a local application gate, not OS-level isolation. SQLite and the CSV remain private local files; restrict filesystem access. Do not commit credentials, real contacts, logs, local-config.json or databases. No model weights, platform-tools or external binaries are bundled. Third-party dependencies retain their respective licenses.
This is experimental software; do not rely on it for emergency or critical communications. Hardware, Gmail setup and messaging UI compatibility require testing on your own machine.

## Tests
Run `python -m unittest -v test_control_ui test_rbac_20261130 test_control_center test_sms_journal_20261130 test_pin_session_20261130 test_priorites_20261130` after local setup. Tests use simulated SMS transport and test data where applicable. Never enable live SMS for tests.

## License
MIT for original project source. See LICENSE.
