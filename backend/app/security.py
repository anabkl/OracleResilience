"""HTTP Basic auth for every API route. Deliberately the simplest thing
that is still not "no auth at all" — this dashboard is a lab-scale,
single-operator tool (the student), not a multi-tenant SaaS, so there is
no user model to build. Credentials come from .env, never hardcoded (see
CLAUDE.md rule 7); comparison is constant-time to avoid a timing side
channel on the password.
"""
import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.config import settings

_security = HTTPBasic()


def require_auth(credentials: HTTPBasicCredentials = Depends(_security)) -> str:
    valid_user = secrets.compare_digest(credentials.username, settings.api_auth_username)
    valid_password = secrets.compare_digest(credentials.password, settings.api_auth_password)
    if not (valid_user and valid_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username
