"""Existing signed Workspace plugin surface, exact actor and session scope."""
from fastapi import APIRouter, HTTPException, Request, Response
router = APIRouter(tags=["context-aware-next-prompt"])
PATH = "/api/plugins/context_aware_next_prompt/v1"
ROUTE_POLICY_MAP = {("POST", PATH):"authenticated"}
ROUTE_AUTHZ_CLASS_MAP = {("POST", PATH):"tenant-member"}

@router.post(PATH)
def suggestion(request:Request,response:Response,body:dict):
    from agents.route_policy import RouteAuthorizationClass
    from agents.webapi.deps import require_hosted_csrf, require_route_authorization
    from agents.context_aware_next_prompt import read_rows, read_or_dismiss, validate_request
    ctx = require_route_authorization(request,authorization_class=RouteAuthorizationClass.TENANT_MEMBER,route_hint="POST "+PATH)
    require_hosted_csrf(request)
    expected = {"X-Semantier-User-Id":ctx.user_id,"X-Semantier-Workspace-Id":ctx.workspace_id,
                "X-Semantier-Organization-Id":ctx.organization_id}
    if any(k in request.headers and request.headers.getlist(k) != [v] for k,v in expected.items()):
        raise HTTPException(403,"Workspace scope changed")
    response.headers["Cache-Control"]="no-store"
    try:
        session,dismiss = validate_request(body)
        # The shared browser uses the public stored-session locator. Reuse
        # the exact native scoped SessionDB key owner; no transport alias lookup.
        from agents.webapi.session_routes import _scoped_pg_session_id
        session = _scoped_pg_session_id(ctx,session)
        return {"suggestion":read_or_dismiss(ctx.hermes_home,session,read_rows(ctx,session),dismiss=dismiss)}
    except (PermissionError,KeyError):
        raise HTTPException(404,"Current owned conversation unavailable") from None
    except ValueError:
        raise HTTPException(422,"Invalid suggestion request") from None
