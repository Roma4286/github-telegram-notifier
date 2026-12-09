from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError

from .....models import User
from .....repositories import UserRepository
from ...auth import create_access_token
from ...deps import SessionDep
from ..users.schemes import UserOut
from .schemes import Token, UserCreate

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, session: SessionDep) -> UserOut:
    users = UserRepository(session)
    if await users.get_by_username(data.username) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username is already taken")
    try:
        user = await users.create(username=data.username, password=data.password)
    except IntegrityError as e:  # registered concurrently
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
    return Token(access_token=create_access_token(user.id))
