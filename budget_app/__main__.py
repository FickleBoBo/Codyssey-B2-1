"""`python -m budget_app` 진입점."""

import sys

from .cli.parser import main

sys.exit(main())
