"""Tests pin the UI language (Vietnamese, the PaperLamp default) so prefs.json and mocked config never decide it."""
import os

os.environ.setdefault("EASYREAD_LANG", "vi")  # PaperLamp: pin the default UI language so tests never read prefs
