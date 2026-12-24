"""Native profile-bound suggestion API; no sys.modules profile scanning."""
from pathlib import Path
from fastapi import APIRouter, HTTPException
router = APIRouter()

@router.post("/v1")
def suggestion(body:dict):
    from hermes_constants import get_hermes_home
    from agents.context_aware_next_prompt import local_rows, read_or_dismiss, validate_request
    try:
        session,dismiss = validate_request(body)
        home = Path(get_hermes_home()).resolve()
        return {"suggestion":read_or_dismiss(home,session,local_rows(home,session),dismiss=dismiss)}
    except (PermissionError,KeyError):
        raise HTTPException(404,"Current profile conversation unavailable") from None
    except ValueError:
        raise HTTPException(422,"Invalid suggestion request") from None
