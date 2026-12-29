import os

from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError


load_dotenv()


# ========================================
# JWT CONFIGURATION
# ========================================

SECRET_KEY = os.getenv("JWT_SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError(
        "JWT_SECRET_KEY is not configured"
    )

ALGORITHM = "HS256"


# ========================================
# OAUTH2
# ========================================

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)


# ========================================
# GET CURRENT USER
# ========================================

def get_current_user(
    token: str = Depends(oauth2_scheme)
):

    try:

        # Decode and verify JWT

        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )


        # ========================================
        # GET TOKEN DATA
        # ========================================

        username = payload.get(
            "username"
        )

        role = payload.get(
            "role"
        )


        # ========================================
        # VALIDATE TOKEN DATA
        # ========================================

        if not username or not role:

            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )


        # ========================================
        # RETURN CURRENT USER
        # ========================================

        return {

            "username":
                username,

            "role":
                role

        }


    except JWTError:

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token"
        )