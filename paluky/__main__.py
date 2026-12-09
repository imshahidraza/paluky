"""Start Paluky:  python -m paluky"""
import argparse
import logging
import mimetypes
import os
import socket
import sys
import threading
import webbrowser

from . import __version__, config


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if os.name != "nt":          # a port just given up by an earlier run counts as free
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def main() -> int:
    parser = argparse.ArgumentParser(prog="paluky", description="Captions for your videos, made on your own computer.")
    parser.add_argument("--port", type=int, default=config.port())
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = parser.parse_args()

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # some Windows computers have these types set wrongly, which stops the browser running the preview
    for ending, kind in ((".js", "text/javascript"), (".wasm", "application/wasm"), (".css", "text/css"),
                         (".woff2", "font/woff2"), (".ttf", "font/ttf")):
        mimetypes.add_type(kind, ending)

    if not _port_free(args.port):
        print(f"Port {args.port} is busy. Paluky may already be running: open http://127.0.0.1:{args.port}\n"
              f"Or start it on another port:  python -m paluky --port {args.port + 1}")
        return 1

    import uvicorn

    from . import hardware, projects, settings
    from .server import app

    config.PROJECTS.mkdir(parents=True, exist_ok=True)
    settings.forget_old()
    projects.recover()
    address = f"http://127.0.0.1:{args.port}"
    print(f"\n  Paluky {__version__}\n  {hardware.summary()['text']}\n\n  Open {address}\n  Press Ctrl+C to stop.\n",
          flush=True)
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(address)).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
