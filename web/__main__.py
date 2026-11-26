"""Run the MedCrypt web app locally: ``python -m web [--port 8000]``."""

from __future__ import annotations

import argparse

import uvicorn

from web.api import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Jalankan aplikasi web MedCrypt v2 secara lokal.")
    parser.add_argument("--host", default="127.0.0.1", help="Default 127.0.0.1: hanya dapat diakses dari mesin ini.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print("PERINGATAN: MedCrypt adalah prototipe lokal; membuka akses jaringan tidak disarankan.")
    print(f"MedCrypt v2 berjalan di http://{args.host}:{args.port}")
    # Access logs are off: paths carry no secrets, but nothing about requests is recorded.
    uvicorn.run(create_app(), host=args.host, port=args.port, access_log=False, log_level="warning")


if __name__ == "__main__":
    main()
