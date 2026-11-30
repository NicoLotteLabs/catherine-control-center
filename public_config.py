"""Non-secret configuration. Real settings belong in ignored local-config.json."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
path=ROOT/'local-config.json'
cfg=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
ADB=cfg.get('adb_path','adb')
SERIAL=cfg.get('adb_serial','')
SUPPORT_EMAIL=cfg.get('support_email','support@example.invalid')
MODEL=cfg.get('ollama_model','qwen3:1.7b')
SMS_ENABLED=cfg.get('enable_live_sms',False) is True
SIGNATURE_TEXT=' - Catherine / '+SUPPORT_EMAIL
