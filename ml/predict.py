"""CLI:  python ml/predict.py path/to/leaf.jpg [crop]"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PIL import Image
from app import app
from services import disease_service as DS
with app.app_context():
    r = DS.predict(Image.open(sys.argv[1]).convert("RGB"), sys.argv[2] if len(sys.argv) > 2 else None)
    print("Model not trained yet" if r is None else json.dumps(DS.build_response(r), indent=1, ensure_ascii=False))
