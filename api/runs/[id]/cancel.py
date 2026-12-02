import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
while not (_ROOT / 'app').is_dir():
    _ROOT = _ROOT.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.vercel_adapter import make_handler

handler = make_handler()
