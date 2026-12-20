"""Single versioned, authenticated request surface for the two native hosts."""

from fastapi import APIRouter, HTTPException, Request, Response

router = APIRouter(tags=["ma-due-diligence"])
PATH = "/api/plugins/ma_due_diligence/v1"
ROUTE_POLICY_MAP = {("POST", PATH): "authenticated"}
ROUTE_AUTHZ_CLASS_MAP = {("POST", PATH): "tenant-member"}


@router.post(PATH)
def ma_due_diligence(request: Request, response: Response, body: dict):
    from agents.route_policy import RouteAuthorizationClass
    from agents.webapi.deps import require_hosted_csrf, require_route_authorization
    from agents.ma_due_diligence_api import run_request

    ctx = require_route_authorization(
        request,
        authorization_class=RouteAuthorizationClass.TENANT_MEMBER,
        route_hint="POST " + PATH,
    )
    require_hosted_csrf(request)
    # Precondition only. Actor and tenancy always come from the signed session.
    expected = {
        "X-Semantier-User-Id": ctx.user_id,
        "X-Semantier-Workspace-Id": ctx.workspace_id,
        "X-Semantier-Organization-Id": ctx.organization_id,
    }
    if any(
        key in request.headers and request.headers.getlist(key) != [value] for key, value in expected.items()
    ):
        raise HTTPException(403, "Workspace scope changed")
    response.headers["Cache-Control"] = "no-store"
    try:
        return run_request(ctx, body)
    except PermissionError:
        raise HTTPException(403, "Authorized development Workspace required") from None
    except (KeyError, FileNotFoundError):
        raise HTTPException(404, "Diligence material unavailable") from None
    except ValueError as error:
        if str(error) in {"REQUEST_CONFLICT", "STALE_BASIS", "PACK_DIGEST_MISMATCH"}:
            raise HTTPException(409, "Reopen the current evidence") from None
        raise HTTPException(422, "Check the scenario and required fields") from None
