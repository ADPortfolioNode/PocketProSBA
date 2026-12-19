"""Port-standard shape for PocketProSBA start.sh."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_port_standard_shape():
    text = (ROOT / "start.sh").read_text()
    assert '("0.0.0.0", port)' in text
    assert '("127.0.0.1", port)' in text
    assert "run_bounded 5" in text  # stub-safe proven Python
    assert "port is already allocated" in text  # compose-up +1 retry
    assert "is busy — using" in text
    assert "--connect-timeout 2" in text
