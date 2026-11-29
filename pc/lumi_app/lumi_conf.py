"""Import for its side effect: loads firmware/config/.env (the single file for secrets and configuration) into os.environ,
keeping variables that are already set. Gives LUMI_OTA_PASSWORD, LUMI_HOST, ANTHROPIC_API_KEY to the tools of this folder."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "firmware" / "config"))
import lumi_env  # noqa: E402

lumi_env.apply()
