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
    parser = argparse.ArgumentParser(description="Run the Resume Parser API.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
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

    display_host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    base = f"http://{display_host}:{args.port}"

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