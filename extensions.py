"""Shared objects that blueprints need. They are connected to the app in app.py."""
import os

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import config                                       # loads .env

# memory:// counts per process; use e.g. redis://... to share counts between processes
limiter = Limiter(get_remote_address, storage_uri=os.getenv("RATELIMIT_STORAGE_URI", "memory://"))
