from fastapi import APIRouter, HTTPException, status
from app.models.schemas import SignInRequest, SignUpRequest, AuthResponse
from app.services.supabase import get_supabase, get_supabase_admin
from app.config import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signin", response_model=AuthResponse)
async def signin(body: SignInRequest):
    """
    Signs in an existing user (owner or caretaker).

    Flow:
    1. Call Supabase Auth to verify email/password and get tokens
    2. Look up the user's tenant and role from our users table
    3. Return both tokens + user context to the Flutter app

    The Flutter app stores access_token and refresh_token securely,
    then sends access_token in the Authorization header on every request.
    """
    supabase = get_supabase()

    # Supabase Auth verifies the password and returns JWTs
    try:
        auth_response = supabase.auth.sign_in_with_password({
            "email": body.email,
            "password": body.password,
        })
    except Exception as e:
        # Supabase raises a generic exception for bad credentials.
        # We catch it and return a clean 401.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not auth_response.user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user_id = auth_response.user.id

    # Fetch the user's app-level profile to get tenant + role
    profile = (
        supabase.table("users")
        .select("tenant_id, role, tenants(name)")
        .eq("id", user_id)
        .single()
        .execute()
    )

    if not profile.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found. Contact your turf admin.",
        )

    return AuthResponse(
        access_token=auth_response.session.access_token,
        refresh_token=auth_response.session.refresh_token,
        user_id=user_id,
        role=profile.data["role"],
        tenant_id=profile.data["tenant_id"],
        tenant_name=profile.data["tenants"]["name"],
    )


@router.post("/signup-caretaker", response_model=AuthResponse)
async def signup_caretaker(body: SignUpRequest):
    """
    Registers a new caretaker for an existing turf.
    Only works if the tenant_slug actually exists — you can't sign up
    for a turf that hasn't been onboarded.

    Note: Owner accounts are created through the /tenants/onboard endpoint,
    not here. This endpoint is caretaker-only.
    """
    if body.role == "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner accounts are created through the onboarding flow",
        )

    supabase = get_supabase()
    admin = get_supabase_admin()

    # Verify the tenant exists first
    tenant_result = (
        supabase.table("tenants")
        .select("id, name")
        .eq("slug", body.tenant_slug)
        .single()
        .execute()
    )

    if not tenant_result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No turf found with slug '{body.tenant_slug}'",
        )

    tenant = tenant_result.data

    # Create the user in Supabase Auth
    # We use admin client here because the anon client can't create users
    # directly in all Supabase configurations
    try:
        auth_result = admin.auth.admin.create_user({
            "email": body.email,
            "password": body.password,
            "email_confirm": True,  # skip email verification for staff accounts
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not create user: {str(e)}",
        )

    new_user_id = auth_result.user.id

    # Insert the user profile into our users table
    profile_result = (
        admin.table("users")
        .insert({
            "id": new_user_id,
            "tenant_id": tenant["id"],
            "email": body.email,
            "full_name": body.full_name,
            "role": "caretaker",
            "is_active": True,
        })
        .execute()
    )

    # Now sign them in to get their tokens
    sign_in = supabase.auth.sign_in_with_password({
        "email": body.email,
        "password": body.password,
    })

    return AuthResponse(
        access_token=sign_in.session.access_token,
        refresh_token=sign_in.session.refresh_token,
        user_id=new_user_id,
        role="caretaker",
        tenant_id=tenant["id"],
        tenant_name=tenant["name"],
    )


@router.post("/signout")
async def signout():
    """
    Signs out the current user. The Flutter app should also clear
    its locally stored tokens regardless of this response.
    """
    supabase = get_supabase()
    supabase.auth.sign_out()
    return {"message": "Signed out successfully"}