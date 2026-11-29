"""Run Lumi's brain against the robot (or fake_head.py).

    uv run python -m lumi_app                              # config.toml or config.example.toml
    uv run python -m lumi_app --host 127.0.0.1 --fake-backends
"""
from __future__ import annotations

import argparse
import asyncio
import logging

try:
    import lumi_conf  # noqa: F401  (loads firmware/config/.env: ANTHROPIC_API_KEY, LUMI_HOST; run from pc/lumi_app)
except ImportError:
    pass

from . import config as C
from .conversation import Conversation
from .latency import LatencyLog
from .link import LinkError


async def _run(args: argparse.Namespace) -> None:
    cfg = C.load(args.config)
    if args.fake_backends:
        C.use_fake_backends(cfg)
    if args.port_base:
        cfg.setdefault("link", {}).update(control_port=args.port_base, mic_port=args.port_base + 1,
                                          speaker_port=args.port_base + 2)
    link = C.make_link(cfg, args.host)
    names = C.backend_names(cfg)
    log_path = C.APP_DIR / C.section(cfg, "log").get("turns_csv", "logs/turns.csv")
    conv = Conversation(link, C.make_vad(cfg), C.make_stt(cfg), C.make_brain(cfg), C.make_tts(cfg),
                        C.make_trigger(cfg), LatencyLog(log_path, names), C.make_settings(cfg))
    logging.info("config %s, backends %s, link %s:%d", cfg["_path"], names, link.host, link.control_port)
    delay = 1.0
    while True:  # the robot may still be booting or joining Wi-Fi
        try:
            await link.connect()
            break
        except LinkError as e:
            logging.warning("waiting for the robot (%s); retry in %.0f s", e, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 10.0)
    logging.info("connected: %s", link.hello)
    try:
        await conv.run()
    finally:
        await link.close()


def main() -> None:
    p = argparse.ArgumentParser(prog="lumi_app", description="Lumi PC brain")
    p.add_argument("--config", help="TOML file (default: config.toml, else config.example.toml)")
    p.add_argument("--host", help="robot host, overrides link.host (127.0.0.1 for fake_head.py)")
    p.add_argument("--port-base", type=int, help="control port; mic +1, speaker +2 (overrides config)")
    p.add_argument("--fake-backends", action="store_true",
                   help="fake STT, echo brain, fake TTS (no models, no network)")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname).1s %(name)s: %(message)s")
    try:
        asyncio.run(_run(args))
    except KeyboardInterrupt:
        pass
    except C.ConfigError as e:
        raise SystemExit(f"config error: {e}")


if __name__ == "__main__":
    main()
