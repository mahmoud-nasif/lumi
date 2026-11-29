"""Link client against the fake robot: hello, commands, events, speaker, barge-in, reconnect."""
import asyncio
import json
import time

import pytest

from conftest import link_for, run, start_head, wait_until
from fake_head import FakeHead
from lumi_app.audio import BYTES_PER_SECOND, tone
from lumi_app.link import HELLO, LinkError, LumiLink


def test_hello_and_commands():
    async def go():
        head = await start_head()
        link = link_for(head)
        await link.connect()
        try:
            assert link.hello == HELLO
            ev = await asyncio.wait_for(link.events.get(), 1)
            assert ev.kind == "HELLO"
            assert await link.version() == "OK lumi-head link 1"
            st = await link.status()
            assert st["link"] == 1
            assert await link.face("E happy") == {"face": "E happy", "ok": True, "reply": "OK E happy"}
            assert (await link.face("E grumpy"))["ok"] is False
            assert (await link.face("G -60 -60"))["ok"] is True
            assert await link.servo(120) == "OK servo 120"
            assert await link.volume(40) == "OK vol 40"
            assert "playing" in await link.speaker_state()
            with pytest.raises(ValueError):
                await link.servo(10)
            assert head.commands[:2] == ["ver", "status"]
        finally:
            await link.close()
            await head.stop()
    run(go())


def test_events_interleaved_with_replies():
    async def go():
        head = await start_head()
        link = link_for(head)
        await link.connect()
        try:
            await link.events.get()  # hello
            async def spam():
                for i in range(30):
                    await head.inject_event(f"FACE TAP {i} 5 1")
                    await asyncio.sleep(0)
            spam_task = asyncio.create_task(spam())
            replies = [await link.servo(30 + i) for i in range(30)]
            await spam_task
            assert replies == [f"OK servo {30 + i}" for i in range(30)]
            events = [await asyncio.wait_for(link.events.get(), 1) for _ in range(30)]
            assert all(e.kind == "FACE" and e.name == "TAP" for e in events)
            assert events[3].args == ("TAP", "3", "5", "1")
        finally:
            await link.close()
            await head.stop()
    run(go())


def test_late_reply_is_not_matched_to_the_next_command():
    async def go():
        # A robot that answers "slow" after 0.5 s: the client times out at 0.2 s and must
        # not hand that late reply to the following command.
        async def handler(reader, writer):
            writer.write(b"EV HELLO lumi-link 1\n")
            while line := await reader.readline():
                cmd = line.decode().strip()
                if cmd == "slow":
                    await asyncio.sleep(0.5)
                    writer.write(b"OK slow\n")
                else:
                    writer.write(b"OK lumi-head link 1\n")
                await writer.drain()
        srv = await asyncio.start_server(handler, "127.0.0.1", 0)
        port = srv.sockets[0].getsockname()[1]
        spk = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
        link = LumiLink("127.0.0.1", port, 1, spk.sockets[0].getsockname()[1], reply_timeout=0.2)
        await link.connect()
        try:
            with pytest.raises(LinkError):
                await link.command("slow")
            assert await link.command("ver", timeout=2) == "OK lumi-head link 1"
        finally:
            await link.close()
            srv.close()
            spk.close()
    run(go())


def test_play_waits_for_spk_end_and_audio_arrives_intact():
    async def go():
        head = await start_head()
        link = link_for(head)
        await link.connect()
        try:
            pcm = tone(440, 0.4)
            t0 = time.monotonic()
            res = await link.play(pcm)
            assert res.ended
            assert res.t_end - t0 >= 0.38  # real-time playback
            assert bytes(head.played) == pcm
            kinds = [e.raw for e in list(link.events._queue)]
            assert "EV SPK START" in kinds and "EV SPK END" in kinds
        finally:
            await link.close()
            await head.stop()
    run(go())


def test_stale_spk_end_does_not_end_a_new_playback():
    async def go():
        head = await start_head()
        link = link_for(head)
        await link.connect()
        try:
            pb = link.begin_playback()
            t0 = time.monotonic()
            await pb.write(tone(300, 0.6))
            await head.inject_event("SPK END")  # e.g. late, from an earlier utterance
            res = await pb.finish()
            assert res.ended and res.t_end - t0 >= 0.55
        finally:
            await link.close()
            await head.stop()
    run(go())


def test_stop_speaking_flushes_and_speaker_still_works():
    async def go():
        head = await start_head()
        link = link_for(head)
        await link.connect()
        try:
            task = asyncio.create_task(link.play(tone(500, 3.0)))
            await asyncio.sleep(0.4)
            task.cancel()  # stop writing first, as the firmware requires
            await asyncio.gather(task, return_exceptions=True)
            n_end = sum(1 for e in list(link.events._queue) if e.raw == "EV SPK END")
            t0 = time.monotonic()
            assert await link.stop_speaking() == "OK"
            # It returned because EV SPK END arrived (after 100 ms of quiet), not by timeout.
            assert 0.09 <= time.monotonic() - t0 < 1.4
            assert sum(1 for e in list(link.events._queue) if e.raw == "EV SPK END") == n_end + 1
            assert "spk stop" in head.commands
            played = len(head.played)
            await asyncio.sleep(0.4)
            assert len(head.played) == played  # nothing left over trickles in
            assert played < 1.0 * BYTES_PER_SECOND
            # Same speaker connection, new utterance plays normally.
            res = await link.play(tone(600, 0.2))
            assert res.ended
            # Nothing playing: plain OK, no event, and no 1.5 s wait.
            t0 = time.monotonic()
            assert await link.stop_speaking() == "OK"
            assert time.monotonic() - t0 < 0.5
            st = await link.speaker_state()
            assert set(st) >= {"playing", "buffered_ms", "underruns", "volume", "client", "amp_on"}
        finally:
            await link.close()
            await head.stop()
    run(go())


def test_command_line_rules():
    async def go():
        head = await start_head()
        link = link_for(head)
        await link.connect()
        try:
            with pytest.raises(ValueError):
                await link.command("x" * 161)
            with pytest.raises(ValueError):
                await link.command("   ")
            assert await link.command("vol 40") == "OK vol 40"
            assert link.reply_timeout >= 4.0  # slow robot commands delay replies
        finally:
            await link.close()
            await head.stop()
    run(go())


def test_reconnects_after_robot_restart():
    async def go():
        head = await start_head()
        ports = dict(head.ports)
        link = link_for(head)
        await link.connect()
        try:
            await head.stop()
            await wait_until(lambda: not link.connected, 3)
            head = FakeHead(control_port=ports["control"], mic_port=ports["mic"],
                            speaker_port=ports["speaker"])
            await head.start()
            await wait_until(lambda: link.connected, 5)
            assert await link.version() == "OK lumi-head link 1"
        finally:
            await link.close()
            await head.stop()
    run(go())


def test_mic_frames_are_aligned_and_paced():
    async def go():
        head = await start_head()
        link = link_for(head)
        await link.connect()
        try:
            frames = link.mic_frames()
            n, t0 = 0, time.monotonic()
            async for frame, _ in frames:
                assert len(frame) == 640
                n += 1
                if n == 25:
                    break
            await frames.aclose()
            assert time.monotonic() - t0 >= 0.4  # 25 x 20 ms, real time
        finally:
            await link.close()
            await head.stop()
    run(go())
