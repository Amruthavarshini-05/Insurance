from fastapi import APIRouter, Depends, HTTPException, Request
from insurance_common.app import request_id
from insurance_common.auth import ADMIN, Principal, get_principal, require_roles
from sqlalchemy.orm import Session

from . import service
from .models import User
from .schemas import CreateUserRequest, LoginRequest, RegisterRequest, TokenResponse, UserOut


def build_router(database, bus) -> APIRouter:
    router = APIRouter(tags=["auth"])
    get_db = database.dependency

    @router.post("/auth/register", status_code=201, response_model=UserOut)
    def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
        return service.create_user(
            db,
            bus,
            email=body.email,
            password=body.password,
            full_name=body.full_name,
            role="CUSTOMER",
            rid=request_id(request),
        )

    @router.post("/auth/login", response_model=TokenResponse)
    def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
        token, user = service.login(db, email=body.email, password=body.password, rid=request_id(request))
        return TokenResponse(access_token=token, expires_in=service.token_ttl(), role=user.role, user_id=user.id)

    @router.get("/auth/me", response_model=UserOut)
    def me(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        user = db.get(User, principal.sub)
        if user is None:
            raise HTTPException(404, "User not found")
        return user

    @router.post("/auth/users", status_code=201, response_model=UserOut)
    def create_user(
        body: CreateUserRequest,
        request: Request,
        principal: Principal = Depends(require_roles(ADMIN)),
        db: Session = Depends(get_db),
    ):
        return service.create_user(
            db,
            bus,
            email=body.email,
            password=body.password,
            full_name=body.full_name,
            role=body.role,
            actor=principal.sub,
            rid=request_id(request),
        )

    return router
