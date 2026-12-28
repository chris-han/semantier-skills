"""Standard Hermes dashboard API entry; domain modules stay in this package."""
from importlib import import_module
from pathlib import Path
from types import ModuleType
import hashlib
import sys

# Hermes' native dashboard loads plugin_api.py as a standalone module. The
# hosted signed owner uses an immutable content-addressed package. Both share
# the exact same domain router; isolate the native relative-import namespace.
if __package__:
    from .geo_routes import router
else:
    source = Path(__file__).resolve().parent
    digest = hashlib.sha256(b"".join((source / name).read_bytes() for name in ("geo_routes.py", "geo_review.py", "browser_observation.py"))).hexdigest()
    name = "_geo_journey_backend_" + digest
    package = ModuleType(name)
    package.__path__ = [str(source)]
    sys.modules.setdefault(name, package)
    router = import_module(name + ".geo_routes").router
