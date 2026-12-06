import sys

from src import checks, loader, measures, warehouse

# Steps run in this order
STEPS = [loader, checks, warehouse, measures]


def main():
    print("CivicPulse pipeline started")
    for step in STEPS:
        step.run()
    print("CivicPulse pipeline finished successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())