"""Read-only saved-fit comparison for a native predeclared batch."""

import argparse

from arspectwin.infer.m1_native_batch_comparison import write_native_comparison


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_directory")
    parser.add_argument("directory")
    args = parser.parse_args()
    print(write_native_comparison(args.batch_directory, args.directory))


if __name__ == "__main__":
    main()
