"""Cluno. Play:  python play.py      Host without a window:  python play.py --server"""
import argparse
import asyncio
import sys


def main():
    a = argparse.ArgumentParser(description="Cluno")
    a.add_argument("--server", action="store_true", help="only host, without a window; the first player to join is the host")
    a.add_argument("--port", type=int, default=47800)
    a = a.parse_args()
    if a.server:
        from cluno.server import Server
        print("Cluno is hosting on port %d. Ctrl+C stops it." % a.port)
        try:
            asyncio.run(Server(a.port, announce=True).main())
        except KeyboardInterrupt:
            pass
        except OSError as e:
            sys.exit("Port %d can't be used: %s" % (a.port, e))
        return
    try:
        from cluno.app import App
    except ImportError as e:
        sys.exit("Cluno needs SDL (%s). Install it with:  python -m pip install -r requirements.txt" % e)
    App().run()


if __name__ == "__main__":
    main()
