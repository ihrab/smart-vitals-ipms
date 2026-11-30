"""Record the model file's SHA-256 fingerprint in its card (models/smart_vitals_model.json).

Run ONLY after training and re-testing a model:   python scripts/fingerprint_model.py
The API checks the fingerprint before loading the model and refuses to start if the file was changed (STRIDE: tampering).
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "smart_vitals_model.joblib"
CARD = ROOT / "models" / "smart_vitals_model.json"

if __name__ == "__main__":
    card = json.loads(CARD.read_text())
    card["sha256"] = hashlib.sha256(MODEL.read_bytes()).hexdigest()
    CARD.write_text(json.dumps(card, indent=2))
    print("Fingerprint", card["sha256"], "written to", CARD.name)
