import sys
from pathlib import Path

from .api import serve_document
from .library import Library

serve_document(Library(Path(sys.argv[1])))
