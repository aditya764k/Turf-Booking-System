from fastapi import APIRouter, HTTPException, status, Depends
from app.models.schemas import GroundCreateRequest, GroundResponse, CurrentUser
from app.services.supabase import get_supabase
from app.dependencies import require_owner, require_staff

router = APIRouter(prefix="/grounds", tags=["grounds"])


@router.post("/", response_model=GroundResponse)
async def create_ground(
    body: GroundCreateRequest,
    current_user: CurrentUser = Depends(require_owner),  # only owners can add grounds
):
    """
    Creates a new court/ground for the owner's turf.

    Notice how we NEVER accept tenant_id from the request body.
    We take it from current_user, which was resolved from the JWT by
    our dependency. This is the key security pattern.
    """
    supabase = get_supabase()

    result = (
        supabase.table("grounds")
        .insert({
            "tenant_id": current_user.tenant_id,  # always from server, never client
            "name": body.name,
            "sport_type": body.sport_type,
            "price_per_slot": body.price_per_slot,
            "is_active": True,
        })
        .execute()
    )

    return GroundResponse.from_db(result.data[0])


@router.get("/", response_model=list[GroundResponse])
async def list_grounds(
    current_user: CurrentUser = Depends(require_staff),
):
    """
    Lists all grounds for the current user's turf.
    RLS ensures this query only returns rows where tenant_id matches,
    but we also explicitly filter for defence-in-depth.
    """
    supabase = get_supabase()

    result = (
        supabase.table("grounds")
        .select("*")
        .eq("tenant_id", current_user.tenant_id)
        .eq("is_active", True)
        .execute()
    )

    return [GroundResponse.from_db(row) for row in result.data]


@router.patch("/{ground_id}", response_model=GroundResponse)
async def update_ground(
    ground_id: str,
    body: GroundCreateRequest,
    current_user: CurrentUser = Depends(require_owner),
):
    """
    Updates a ground. We filter by BOTH ground_id AND tenant_id —
    this prevents an owner from updating another tenant's ground
    even if they somehow knew the UUID.
    """
    supabase = get_supabase()

    result = (
        supabase.table("grounds")
        .update({
            "name": body.name,
            "sport_type": body.sport_type,
            "price_per_slot": body.price_per_slot,
        })
        .eq("id", ground_id)
        .eq("tenant_id", current_user.tenant_id)  # double check — never trust just the id
        .execute()
    )

    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ground not found",
        )

    return GroundResponse.from_db(result.data[0])


@router.delete("/{ground_id}")
async def deactivate_ground(
    ground_id: str,
    current_user: CurrentUser = Depends(require_owner),
):
    """
    Soft delete — we never hard delete grounds because it would
    orphan historical booking records. We just mark is_active=False.
    """
    supabase = get_supabase()

    result = (
        supabase.table("grounds")
        .update({"is_active": False})
        .eq("id", ground_id)
        .eq("tenant_id", current_user.tenant_id)
        .execute()
    )

    if not result.data:
        raise HTTPException(status_code=404, detail="Ground not found")

    return {"message": "Ground deactivated"}