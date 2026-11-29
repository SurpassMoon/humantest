import argparse
import sys
from pathlib import Path

import yaml

from .demo import serve
from .model import Model, ModelError
from .runner import run_case
from .spec import SpecError, load_actions, load_case


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def actions_option(parser):
    parser.add_argument("--actions-dir", type=Path, default=Path("actions"))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="humantest")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run a YAML case")
    run.add_argument("case", type=Path)
    run.add_argument("--url", required=True)
    strategy = run.add_mutually_exclusive_group()
    strategy.add_argument("--human", dest="human", action="store_true", default=True)
    strategy.add_argument("--fast", dest="human", action="store_false")
    run.add_argument("--headed", action="store_true")
    run.add_argument("--timeout-ms", type=positive, default=5000)
    run.add_argument("--reports-dir", type=Path, default=Path("reports"))
    actions_option(run)
    gen = commands.add_parser("gen", help="generate a case from an action catalog")
    gen.add_argument("prompt")
    gen.add_argument("-o", "--output", required=True, type=Path)
    actions_option(gen)
    actions = commands.add_parser("actions", help="inspect available actions")
    action_list = actions.add_subparsers(dest="action_command", required=True).add_parser("list")
    actions_option(action_list)
    demo = commands.add_parser("demo", help="serve the demo shop on loopback")
    demo.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            if not 0 <= args.port <= 65535:
                raise SpecError("--port must be between 0 and 65535")
            serve(args.port)
            return 0
        catalog = load_actions(args.actions_dir)
        if args.command == "actions":
            for name, action in sorted(catalog.items()):
                fields = ", ".join(action.get("inputs", {}))
                print(f"{name}({fields})")
        elif args.command == "gen":
            case = Model().generate(args.prompt, catalog, args.output.stem)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as stream:
                yaml.safe_dump(case, stream, allow_unicode=True, sort_keys=False)
            print(f"Generated {args.output}")
        else:
            case = load_case(args.case, catalog)
            return run_case(case, catalog, args.url, human=args.human, headed=args.headed,
                            timeout=args.timeout_ms, reports=args.reports_dir)
    except (SpecError, ModelError, OSError, UnicodeError) as error:
        print(f"humantest: {error}", file=sys.stderr)
        return 2
    return 0
