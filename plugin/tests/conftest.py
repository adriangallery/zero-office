import os
import sys

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ("", "hooks"):
    path = os.path.join(PLUGIN, sub) if sub else PLUGIN
    if path not in sys.path:
        sys.path.insert(0, path)
