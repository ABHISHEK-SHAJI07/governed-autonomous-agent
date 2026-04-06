import sys
import os

# Always add the project root (C:\agent) to Python's search path
# This ensures any module can find 'modules/' regardless of how it's invoked
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)