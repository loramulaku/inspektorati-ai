"""Staff authentication: login, refresh, logout, me.

There is no self-registration: staff accounts are created only by an admin
(POST /admin/users) or by the seed script. Citizens never use these
endpoints; they stay anonymous.

Tokens (the same for every role):
- ACCESS token (15 min): returned in the login / refresh JSON; the frontend keeps
  it in localStorage and sends it as "Authorization: Bearer <token>".
- REFRESH token (7 days): ONLY an httpOnly cookie (Path=/auth, SameSite=Lax,
  Secure in production). It never appears in a response body and JavaScript
  cannot read it. Only its SHA-256 hash is stored (refresh_tokens), so it can
  be revoked.
- ROTATION: every refresh issues a new refresh token (new cookie) and revokes
  the old one. A revoked token is always rejected; a ROTATED token used again
  means it was copied, so every refresh token of the user is revoked (every
  session ends). Tabs never race: the frontend refreshes under a cross-tab lock. The token row
  is locked while it is checked and rotated, so even two calls at the same instant cannot both
  rotate it.
"""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import config, limits
from app.core.errors import ApiError
from app.core.security import (
    REFRESH,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.models import Kategori, Perdorues, RefreshToken
from app.db.session import get_db
from app.schemas.users import AccessToken, LoginIn, LoginOut, Sektor, UserOut
from app.services.users import revoke_all_refresh_tokens, utcnow

router = APIRouter(prefix="/auth", tags=["auth"])

WRONG_CREDENTIALS = "Email ose fjalëkalim i pasaktë"
ACCOUNT_DISABLED = "Llogaria juaj është çaktivizuar. Kontaktoni administratorin."
INVALID_REFRESH = "Seanca ka skaduar. Ju lutemi kyçuni përsëri."
COOKIE_PATH = "/auth"  # the cookie goes only to /auth/login, /auth/refresh, /auth/logout

# Checked against when the email does not exist, so a wrong email takes as long
# as a wrong password and does not reveal which emails are registered.
_DUMMY_HASH = hash_password("dummy-password-for-timing")


# --- the refresh cookie -------------------------------------------------------------------------

def set_refresh_cookie(response, token):
    response.set_cookie(
        key=config.REFRESH_COOKIE_NAME,
        value=token,
        max_age=config.REFRESH_TOKEN_DAYS * 24 * 3600,
        path=COOKIE_PATH,
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite=config.COOKIE_SAMESITE,
    )


def clear_refresh_cookie(response):
    response.delete_cookie(key=config.REFRESH_COOKIE_NAME, path=COOKIE_PATH, httponly=True,
                           secure=config.COOKIE_SECURE, samesite=config.COOKIE_SAMESITE)


def _issue_refresh(db, user, response):
    """A new refresh token for the user: stored as a hash, sent as the cookie. Returns the row."""
    token, expires_at = create_refresh_token(user.id)
    row = RefreshToken(perdoruesi_id=user.id, token=hash_token(token), expires_at=expires_at.replace(tzinfo=None))
    db.add(row)
    db.flush()
    set_refresh_cookie(response, token)
    return row


def _session_expired(db=None):
    """401 that also clears the cookie (the client must log in again)."""
    if db is not None:
        db.commit()  # keep a theft revocation even though the request fails
    response = Response()
    clear_refresh_cookie(response)
    raise ApiError(status.HTTP_401_UNAUTHORIZED, "session_expired", INVALID_REFRESH,
                   headers={"set-cookie": response.headers["set-cookie"]})


# --- endpoints ----------------------------------------------------------------------------------------

@router.post("/login", response_model=LoginOut)
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    limits.check_login(request, data.email)  # 429 after too many wrong passwords (STEP 37)
    user = db.scalar(select(Perdorues).where(Perdorues.email == data.email))
    password_ok = verify_password(data.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok:
        limits.login_failed(request, data.email)
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "wrong_credentials", WRONG_CREDENTIALS)
    limits.login_succeeded(request, data.email)
    if not user.aktiv:
        raise ApiError(status.HTTP_403_FORBIDDEN, "account_disabled", ACCOUNT_DISABLED)

    _issue_refresh(db, user, response)
    db.commit()
    return LoginOut(access_token=create_access_token(user.id, user.role), user=UserOut.model_validate(user))


@router.post("/refresh", response_model=AccessToken)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    """A new access token (and a NEW refresh cookie) from the refresh cookie. A token in
    the request body is never read."""
    token = request.cookies.get(config.REFRESH_COOKIE_NAME)
    payload = decode_token(token, REFRESH) if token else None
    # FOR UPDATE (STEP 34): two refreshes with the same cookie at the same instant are handled one
    # after the other, so the second one sees the rotation and is treated as reuse. Without the lock
    # both could read the row as unused, both rotate, and a copied token would go unnoticed.
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token == hash_token(token))
                       .with_for_update()) if payload is not None else None
    now = utcnow()
    if payload is None or stored is None or stored.expires_at <= now:
        _session_expired()

    if stored.revoked:
        if stored.replaced_by_id is not None:
            # a rotated token used again: someone else holds a copy → end every session
            revoke_all_refresh_tokens(db, stored.perdoruesi_id)
            _session_expired(db)
        _session_expired()  # revoked by logout / deactivation

    user = db.get(Perdorues, stored.perdoruesi_id)
    if user is None or not user.aktiv:
        _session_expired()

    new = _issue_refresh(db, user, response)
    stored.revoked = True
    stored.revoked_at = now
    stored.replaced_by_id = new.id
    db.commit()
    return AccessToken(access_token=create_access_token(user.id, user.role))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: Session = Depends(get_db)):
    """Revoke the refresh token of the cookie and clear the cookie. Always 204, so
    logging out twice (or with an expired access token) is harmless."""
    token = request.cookies.get(config.REFRESH_COOKIE_NAME)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token == hash_token(token))) if token else None
    if stored is not None and not stored.revoked:
        stored.revoked = True
        stored.revoked_at = utcnow()
        db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_refresh_cookie(response)
    return response


@router.get("/me", response_model=UserOut)
def me(user: Perdorues = Depends(get_current_user)):
    return user


@router.get("/sektoret", response_model=list[Sektor])
def sektoret(db: Session = Depends(get_db)):
    """Sectors for the user forms: the top-level categories."""
    return db.scalars(select(Kategori).where(Kategori.parent_id.is_(None)).order_by(Kategori.emri)).all()
