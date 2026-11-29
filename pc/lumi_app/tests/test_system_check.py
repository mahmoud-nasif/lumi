import argparse
import asyncio

from conftest import start_head
from system_check import run


def args(ports, **kw):
    base = dict(host="127.0.0.1", control_port=ports[0], mic_port=ports[1], speaker_port=ports[2], looks=False, tone=False, servo=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_system_check_against_fake_head(capsys):
    async def go():
        head = await start_head()
        try:
            return await run(args((head.ports["control"], head.ports["mic"], head.ports["speaker"]), looks=True, tone=True, servo=True))
        finally:
            await head.stop()

    code = asyncio.run(go())
    out = capsys.readouterr().out
    assert code == 0, out
    assert "FAIL" not in out.replace("0 FAILED", ""), out
    # the fake robot has no update password and serves no /face_ota: both are warnings, not failures
    assert "WARN  XIAO built with the update password" in out and "WARN  XIAO serves /face_ota" in out, out
    # steps that need a person are not-checked warnings when there is no terminal
    assert "WARN  a clean 440 Hz tone is heard" in out and "WARN  servo moved as commanded" in out, out
    assert "PASS  UART link at 921600" in out and "PASS  face board answers VER" in out, out


def test_system_check_without_robot_fails_cleanly(capsys):
    code = asyncio.run(run(args((1, 2, 3))))
    assert code == 1
    assert "FAIL  XIAO reachable" in capsys.readouterr().out
