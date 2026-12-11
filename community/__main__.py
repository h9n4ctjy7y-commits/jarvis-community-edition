import argparse
import webbrowser

from . import __version__
from .providers import perform
from .server import create_server


def main():
    parser = argparse.ArgumentParser(description="JARVIS Community Edition")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--demo-check", action="store_true", help="run a deterministic offline smoke test")
    args = parser.parse_args()
    if args.demo_check:
        result = perform({"provider": "demo"}, [{"role": "user", "content": "Hello"}])
        if "Hello" not in result:
            raise SystemExit("Offline demo did not return the expected response.")
        print("Offline demo ready.")
        return
    with create_server() as server:
        url = f"http://{server.address}/#{server.token}"
        try:
            opened = webbrowser.open(url)
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            raise SystemExit("No browser opened. Set a default desktop browser and restart.")
        print("Community session open. Use End session or press Ctrl+C to quit.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
