"""Command line entry point: python -m offlinedoc.cli <command>."""

import argparse

from offlinedoc import config, doctor


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="offlinedoc", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="check Python, packages, llama-server and model files")
    parser.parse_args(argv)
    config.load_env()
    print(doctor.report())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
