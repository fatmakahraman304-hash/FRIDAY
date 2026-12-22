import os
import sys

from core.trials import main

code = main(sys.argv[1:])
sys.stdout.flush()
os._exit(code)                                # background threads of what was tried do not hold the audit
