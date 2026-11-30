import os
import sys
import tempfile
from pathlib import Path

# tests keep their videos and models in a throwaway folder, and use stand-in speech
_tmp = Path(tempfile.mkdtemp(prefix="paluky-test-"))
os.environ["PALUKY_DATA"] = str(_tmp / "data")
os.environ["PALUKY_MODELS"] = str(_tmp / "models")
os.environ["PALUKY_FAKE_SPEECH"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
