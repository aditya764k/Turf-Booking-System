from fastapi import APIRouter, HTTPException, status
from app.models.schemas import TenantOnboardRequest, TenantResponse
from app.services.supabase import get_supabase_admin

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.post("/onboard", response_model=TenantResponse)
async def onboard_tenant(body: TenantOnboardRequest):
    """
    Creates a brand new turf on your platform.

    This is the endpoint YOU call (or your admin panel calls) when
    a new turf owner signs a contract with you. It:
    1. Creates the tenant record (the turf's identity on your platform)
    2. Creates the owner's Supabase Auth account
    3. Links them together in the users table

    This uses the admin client (bypasses RLS) because at onboarding
    time, the tenant doesn't exist yet — RLS would block the insert.

    In production you'd protect this endpoint with an internal API key
    so only you can call it, not anyone on the internet.
    """
    admin = get_supabase_admin()

    # Check slug is not already taken
    existing = (
        admin.table("tenants")
        .select("id")
        .eq("slug", body.slug)
        .execute()
    )
    if existing.data:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Slug '{body.slug}' is already taken",
        )

    # Step 1 — Create the tenant
    tenant_result = (
        admin.table("tenants")
        .insert({
            "name": body.name,
            "slug": body.slug,
            "timezone": body.timezone,
            "primary_color": body.primary_color,
            "plan": "basic",
        })
        .execute()
    )
    tenant = tenant_result.data[0]

    # Step 2 — Create the owner in Supabase Auth
    try:
        auth_result = admin.auth.admin.create_user({
            "email": body.owner_email,
            "password": body.owner_password,
            "email_confirm": True,
        })
    except Exception as e:
        # Roll back the tenant if user creation fails
        admin.table("tenants").delete().eq("id", tenant["id"]).execute()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not create owner account: {str(e)}",
        )

    owner_id = auth_result.user.id

    # Step 3 — Create the owner's profile in our users table
    admin.table("users").insert({
        "id": owner_id,
        "tenant_id": tenant["id"],
        "email": body.owner_email,
        "full_name": body.owner_full_name,
        "role": "owner",
        "is_active": True,
    }).execute()

    return TenantResponse(
        id=tenant["id"],
        name=tenant["name"],
        slug=tenant["slug"],
        primary_color=tenant["primary_color"],
        timezone=tenant["timezone"],
        plan=tenant["plan"],
    )