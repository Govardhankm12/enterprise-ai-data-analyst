import os

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import OAuth2PasswordRequestForm
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta, timezone


load_dotenv()


router = APIRouter()


# ========================================
# PASSWORD HASHING
# ========================================

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)


# ========================================
# JWT CONFIGURATION
# ========================================

SECRET_KEY = os.getenv("JWT_SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError(
        "JWT_SECRET_KEY is not configured"
    )

ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_HOURS = 1


# ========================================
# TEMPORARY USERS
# Later these will come from PostgreSQL
# ========================================

DEMO_USER_ENV_VARS = {
    "analyst": "ANALYST_PASSWORD",
    "manager": "MANAGER_PASSWORD",
    "admin": "ADMIN_PASSWORD",
}


def load_users():
    users = {}
    missing = []

    for username, env_var in DEMO_USER_ENV_VARS.items():
        password = os.getenv(env_var)

        if not password:
            missing.append(env_var)
            continue

        users[username] = {
            "username": username,
            "password": pwd_context.hash(password),
            "role": username,
        }

    if missing:
        raise RuntimeError(
            "Missing required password environment variable(s): "
            + ", ".join(missing)
        )

    return users


USERS = load_users()


# ========================================
# LOGIN
# ========================================

@router.post("/login")
def login(
    form_data: OAuth2PasswordRequestForm = Depends()
):

    # Find user

    user = USERS.get(
        form_data.username
    )


    # Invalid username

    if not user:

        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )


    # Verify password

    if not pwd_context.verify(
        form_data.password,
        user["password"]
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )


    # ========================================
    # CREATE JWT
    # ========================================

    expiration_time = (
        datetime.now(timezone.utc)
        + timedelta(
            hours=ACCESS_TOKEN_EXPIRE_HOURS
        )
    )


    token_data = {

        "username":
            user["username"],

        "role":
            user["role"],

        "exp":
            expiration_time

    }


    token = jwt.encode(
        token_data,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


    # ========================================
    # RESPONSE
    # ========================================

    return {

        "access_token":
            token,

        "token_type":
            "bearer",

        "role":
            user["role"]

    }