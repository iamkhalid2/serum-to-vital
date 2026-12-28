"""PyInstaller entry point. The self-test drives the same window as a normal launch."""

import sys
from serum2vital.desktop import main

if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--self-test":
        from smoke import exercise

        raise SystemExit(exercise(*sys.argv[2:]))
    raise SystemExit(main())
