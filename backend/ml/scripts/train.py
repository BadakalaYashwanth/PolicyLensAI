"""Thin wrapper: python -m ml.scripts.train  ==  python -m ml.training.train"""

import sys

from ml.training.train import main

if __name__ == "__main__":
    sys.exit(main())
