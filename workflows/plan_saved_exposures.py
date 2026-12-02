"""One-shot saved-mean exposure planning, with no new spectra or inverse fits."""

import argparse

from arspectwin.simulate.m1_saved_exposure_plan import write_saved_exposure_plan


def main() -> None:
    parser = argparse.ArgumentParser(description="Plan exposures from saved pre-ADC means.")
    parser.add_argument("config")
    parser.add_argument("output")
    args = parser.parse_args()
    print(write_saved_exposure_plan(args.config, args.output))


if __name__ == "__main__":
    main()
