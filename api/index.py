import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SITE = os.environ.get("SITE", "portal").strip().lower()

if SITE == "cenro":
    from cenro import create_app
elif SITE == "partner":
    from partner import create_app
elif SITE == "resident":
    from resident import create_app
else:
    from portal import create_app

app = create_app()
