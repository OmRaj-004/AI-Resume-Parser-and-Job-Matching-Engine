"""
Convenience launcher: ``python run.py``

Starts the API with sensible defaults and prints the URLs to visit.
Pass ``--reload`` for auto-reload during development or ``--port N`` to change
the port.
"""

from __future__ import annotations

import argparse
import sys


def main() -> int:
    from backend import config

    parser = argparse.ArgumentParser(description="Run the Resume Parser API.")
    parser.add_argument("--host", default=config.APP_HOST, help=f"Bind address (default: {config.APP_HOST})")
    parser.add_argument("--port", type=int, default=config.APP_PORT, help=f"Port (default: {config.APP_PORT})")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    args = parser.parse_args()

    try:
        import uvicorn
    except ImportError:
        print(
            "uvicorn is not installed.\n"
            "Activate your virtual environment and run:\n"
            "    pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    if args.host in ("127.0.0.1", "0.0.0.0") and args.port == config.APP_PORT:
        base = config.APP_PUBLIC_URL.rstrip("/")
        if args.port != 80 and not base.endswith(f":{args.port}"):
            base = f"{base}:{args.port}"
    else:
        display_host = "ai-resume-parser.jme" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
        base = f"http://{display_host}" if args.port == 80 else f"http://{display_host}:{args.port}"

    print("")
    print("  AI Resume Parser & Job Matching Engine")
    print("  " + "-" * 46)
    print(f"  Application : {base}")
    print(f"  API docs    : {base}/api/docs")
    print(f"  Health      : {base}/api/health")
    print("  " + "-" * 46)
    print("  Press Ctrl+C to stop.")
    print("")

    uvicorn.run(
        "backend.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())