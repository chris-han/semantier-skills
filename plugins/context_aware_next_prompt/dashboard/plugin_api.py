"""Native profile-bound suggestion API; no sys.modules profile scanning."""
from pathlib import Path
from fastapi import APIRouter, HTTPException
from importlib.util import module_from_spec, spec_from_file_location

# Native dashboard plugin host loads this file without a package parent.
# Bind only to its own admitted package file, never sys.modules/profile scanning.
_source=Path(__file__).resolve().parent.parent/"native.py"
_spec=spec_from_file_location("_next_prompt_native_dashboard_core",_source)
if not _spec or not _spec.loader:
    raise ImportError("Next-Prompt native package core unavailable")
_core=module_from_spec(_spec)
_spec.loader.exec_module(_core)
router = APIRouter()

@router.post("/v1")
def suggestion(body:dict):
    from hermes_constants import get_hermes_home
    try:
        session,dismiss = _core.validate_request(body)
        home = Path(get_hermes_home()).resolve()
        return {"suggestion":_core.read_or_dismiss(home,session,_core.local_rows(home,session),dismiss=dismiss)}
    except (PermissionError,KeyError):
        raise HTTPException(404,"Current profile conversation unavailable") from None
    except ValueError:
        raise HTTPException(422,"Invalid suggestion request") from None
