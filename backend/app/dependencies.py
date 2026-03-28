from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from app.config import get_settings
from app.models.schemas import CurrentUser
from app.services.supabase import get_supabase 

# HTTPBearer extracts the token from the "Authorization: Bearer <token>" header
# auto_error=False means we handle the missing token error ourselves (better messages)
bearer_scheme = HTTPBearer(auto_error=False)

async def get_current_user(
        credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> CurrentUser:
    
    
    # Step 1 — Make sure a token was actually sent

    if not credentials:
        raise HTTPException(
            status_code = status.HTTP_401_UNAUTHORIZED,
            detail = "No authentication token provided",
            headers = {"WWW-Authenticate": "Bearer"},   
        )
    
    token = credentials.credentials
    settings = get_settings()

     # Step 2 — Verify the JWT signature and decode it

    try:
       payload = jwt.decode(
           token,
           settings.supabase_jwt_secret,
           algorithms=["HS256"],
           options={"verify_aud": False},  # Supabase tokens don't have an "aud" claim
       )
    except JWTError as e:
        raise HTTPException(
            status_code = status.HTTP_401_UNAUTHORIZED,
            detail = f"Invalid token: {str(e)}",
            headers = {"WWW-Authenticate": "Bearer"},
        )
    
     # Step 3 — Extract the user_id from 'sub' (subject) claim

    user_id : str = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code = status.HTTP_401_UNAUTHORIZED,
            detail = "Token payload missing 'sub' claim",
        )
    

    # Step 4 — Look up the user's app-level profile (tenant + role)
    supabase = get_supabase()
    result = (
        supabase.table("users")
        .select("id, tenant_id, role , email")
        .eq("id", user_id)
        .single()
        .execute()
    )

    if not result.data:
        raise HTTPException(
            status_code = status.HTTP_401_UNAUTHORIZED,
            detail = "User not found",
        )
    
    user_row = result.data

    # Step 5 — Return a fully resolved, trusted CurrentUser

    return CurrentUser (
        user_id = user_row["id"],
        tenant_id = user_row["tenant_id"],
        role = user_row["role"],    
        email = user_row["email"],
    )   


def require_owner(current_user : CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if current_user.role != "owner":
        raise HTTPException(
            status_code = status.HTTP_403_FORBIDDEN,
            detail = "This action requires owner privileges",
        )
    return current_user


def require_staff(current_user : CurrentUser = Depends(get_current_user)) -> CurrentUser:

    return current_user


