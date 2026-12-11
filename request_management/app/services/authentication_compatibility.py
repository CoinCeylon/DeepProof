"""Person 2 authentication dependency overrides; no session store."""
from dataclasses import dataclass
from typing import Protocol, Annotated
from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from app import browser_authentication as browser
from request_management.app.services.request_api_dependencies import (
    bearer_scheme, get_authenticated_user_id, get_authenticated_device_id,
)

class Identity(Protocol):
    user_id: str
    device_id: str

class AuthenticationService(Protocol):
    def authenticate(self, request: Request) -> Identity: ...

@dataclass(frozen=True)
class AuthenticatedContext:
    user_id: str
    device_id: str



def get_authoritative_identity() -> Identity:
    raise HTTPException(
        503,
        detail={
            "code": "AUTHENTICATION_UNAVAILABLE",
            "message": "Authoritative authentication is unavailable.",
        },
    )


def install_authentication(app: FastAPI, service: AuthenticationService) -> None:
    """Install once at startup, using the shared authoritative service instance."""
    if not callable(getattr(service, 'authenticate', None)):
        raise TypeError('Authoritative authentication service required.')
    if any(key in app.dependency_overrides for key in (get_authenticated_user_id, get_authenticated_device_id)):
        raise RuntimeError('Authentication overrides already configured.')

    def resolve(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]) -> Identity:
        if not browser.is_browser_request(request) and (
            credentials is None
            or not credentials.credentials
            or any(c.isspace() for c in credentials.credentials)
        ):
            raise HTTPException(401, detail={'code':'AUTHENTICATION_REQUIRED','message':'Authentication is required.'}, headers={'WWW-Authenticate':'Bearer'})
        try:
            identity = service.authenticate(request)
            user, device = identity.user_id, identity.device_id
            if any(not isinstance(v, str) or not v.strip() for v in (user, device)):
                raise ValueError('Malformed identity')
        except HTTPException as exc:
            if exc.status_code in (400, 401, 403, 409, 503):
                headers = dict(exc.headers or {})
                if exc.status_code == 401:
                    headers['WWW-Authenticate'] = 'Bearer'
                raise HTTPException(exc.status_code, detail=exc.detail, headers=headers) from exc
            raise HTTPException(503, detail={'code':'AUTHENTICATION_UNAVAILABLE','message':'Authoritative authentication is unavailable.'}) from exc
        except Exception as exc:
            raise HTTPException(503, detail={'code':'AUTHENTICATION_UNAVAILABLE','message':'Authoritative authentication is unavailable.'}) from exc
        return identity

    def user_id(identity: Annotated[Identity, Depends(get_authoritative_identity)]) -> str:
        return identity.user_id

    def device_id(identity: Annotated[Identity, Depends(get_authoritative_identity)]) -> str:
        return identity.device_id

    app.dependency_overrides[get_authoritative_identity] = resolve
    app.dependency_overrides[get_authenticated_user_id] = user_id
    app.dependency_overrides[get_authenticated_device_id] = device_id
