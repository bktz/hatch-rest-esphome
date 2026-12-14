"""The Hatch's own page and the Home Assistant card, compared screen by screen in front of the same pretend Hatch
(tests/match/match.mjs). The two are meant to be the same but for what only one of them can do
(tests/match/exceptions.json). What still differs is written down in tests/match/baseline.json; this fails when
a difference appears that is not there, so neither side drifts further while the list is worked down.

The card is not in this repository: MATCH_CARD names its hatch-app.js (or a built card file), or the first line of
tests/match/card.path does (a file of one's own, not tracked). Without either the test is skipped."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from test_hatch_web import _playwright, json_library

ROOT = Path(__file__).resolve().parents[1]


def _card():
    named = os.environ.get("MATCH_CARD")
    kept = ROOT / "tests/match/card.path"
    if not named and kept.is_file():
        named = kept.read_text().splitlines()[0].strip()
    return Path(named).expanduser() if named else None


def test_the_page_and_the_card_show_the_same(tmp_path):
    node, card = shutil.which("node"), _card()
    home, browser = _playwright()
    if card is None or not card.is_file():
        pytest.skip("the Home Assistant card is not here (MATCH_CARD or tests/match/card.path names it)")
    if not node or home is None or not browser or not Path(browser).is_file():
        pytest.skip("node, playwright-core (PW_FROM) or a Chromium (CHROMIUM) is not here")
    json_library()   # (the simulator is built from the firmware's sources: skips when that cannot be done)
    env = dict(os.environ, PW_FROM=str(home), CHROMIUM=browser, MATCH_CARD=str(card))
    done = subprocess.run([node, str(ROOT / "tests/match/match.mjs"), "sim", str(tmp_path)], env=env, capture_output=True, text=True, timeout=600)
    new = [line for line in done.stdout.splitlines() if line.startswith("NEW DIFFERENCE") or line.startswith("page errors")]
    assert done.returncode == 0 and "MATCH OK" in done.stdout, "\n".join(new) or (done.stdout[-1500:] + done.stderr[-1500:])
