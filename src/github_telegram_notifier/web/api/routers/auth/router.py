from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError

from .....config import settings
from .....models import User
from .....repositories import RefreshTokenRepository, UserRepository
from ...auth import create_access_token
from ...deps import CurrentUser, SessionDep
from ..users.schemes import UserOut
from .schemes import RefreshTokenIn, Token, UserCreate

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_TOKEN_TTL = timedelta(days=settings.refresh_token_expire_days)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, session: SessionDep) -> UserOut:
    users = UserRepository(session)
    if await users.get_by_username(data.username) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username is already taken")
    try:
        user = await users.create(username=data.username, password=data.password)
    except IntegrityError as e:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Username is already taken"
        ) from e
    return UserOut.model_validate(user)


@router.post("/token")
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep
) -> Token:
    user: User | None = await UserRepository(session).get_by_username(form.username)
    if user is None or not await user.check_password(form.password):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    refresh_token = await RefreshTokenRepository(session).create(
        user_id=user.id, ttl=REFRESH_TOKEN_TTL
    )
    return Token(access_token=create_access_token(user.id), refresh_token=refresh_token)


@router.post("/refresh")
async def refresh(data: RefreshTokenIn, session: SessionDep) -> Token:
    """Exchanges a refresh token for a new pair; the old one stops working."""
    rotated = await RefreshTokenRepository(session).rotate(
        data.refresh_token, ttl=REFRESH_TOKEN_TTL
    )
    if rotated is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Invalid or expired refresh token"
        )
    user_id, refresh_token = rotated
    return Token(access_token=create_access_token(user_id), refresh_token=refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshTokenIn, session: SessionDep) -> None:
    """Closes the session of the refresh token.

    Access tokens already issued stay valid until they expire.
    """
    await RefreshTokenRepository(session).revoke(data.refresh_token)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(user: CurrentUser, session: SessionDep) -> None:
    """Closes every session of the user, on all devices."""
    await RefreshTokenRepository(session).revoke_all(user.id)
