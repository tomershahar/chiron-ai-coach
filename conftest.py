# Make tests independent of the venv's editable-install .pth file: on this machine
# something (likely iCloud file provider — project lives under ~/Documents) sets the
# macOS UF_HIDDEN flag on site-packages/*.pth, and modern CPython skips hidden .pth
# files, silently dropping src/ from sys.path.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
