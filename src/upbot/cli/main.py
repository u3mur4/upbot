import argparse
import sys
import os
import glob


def find_subcommands():
    main_path = os.path.dirname(__file__)
    command_files = glob.glob(os.path.join(main_path, "*.py"))
    skip = ["main.py", "__init__.py"]
    return [
        os.path.basename(f)[:-3]
        for f in command_files
        if os.path.isfile(f) and os.path.basename(f) not in skip
    ]


def main():
    main_parser = argparse.ArgumentParser(
        description="Custom CLI tool with subcommands", add_help=False
    )
    subparsers = main_parser.add_subparsers(title="subcommands", dest="subcommand")

    subcommands = find_subcommands()
    for subcommand in subcommands:
        subparsers.add_parser(subcommand, add_help=False)

    # Parse only ls and sync subcommands
    args, _ = main_parser.parse_known_args()

    # If no subcommand is provided or -h/--help is passed, print custom help message
    if args.subcommand is None and ("-h" in sys.argv or "--help" in sys.argv):
        print("upbot cli tools\n")
        main_parser.print_usage()
        sys.exit()

    for subcommand in subcommands:
        if args.subcommand == subcommand:
            sys.argv.remove(subcommand)  # Remove the subcommand
            # import module
            module = __import__("upbot.cli." + subcommand, fromlist=["main"])
            # Call the main function
            module.main()


if __name__ == "__main__":
    main()
