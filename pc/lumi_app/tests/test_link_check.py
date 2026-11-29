import asyncio

from conftest import start_head
from link_check import check


def test_link_check_passes_against_fake_head(capsys):
    async def go():
        head = await start_head()
        try:
            ports = (head.ports["control"], head.ports["mic"], head.ports["speaker"])
            # 1 s of mic instead of 5 s keeps the suite fast; the step is otherwise identical.
            return await check("127.0.0.1", ports, mic_seconds=1.0, face_pause=0.1)
        finally:
            await head.stop()

    code = asyncio.run(go())
    out = capsys.readouterr().out
    assert code == 0, out
    lines = [l for l in out.splitlines() if l.startswith(("PASS", "FAIL"))]
    assert len(lines) == 7 and all(l.startswith("PASS") for l in lines), out
    assert "ALL PASS" in out


def test_link_check_fails_cleanly_without_robot(capsys):
    code = asyncio.run(check("127.0.0.1", (1, 2, 3), mic_seconds=0.1))
    assert code == 1
    assert "FAIL" in capsys.readouterr().out
