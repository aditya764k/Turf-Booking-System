from fastapi import APIRouter, HTTPException, status, Depends, Query
from datetime import date as date_type
from app.models.schemas import (
    SlotTemplateCreateRequest, SlotTemplateResponse,
    AvailabilityResponse, CurrentUser
)
from app.services.supabase import get_supabase
from app.services.booking_service import get_availability
from app.dependencies import require_owner, require_staff

router = APIRouter(prefix="/slots", tags=["slots"])


@router.post("/templates", response_model=SlotTemplateResponse)
async def create_slot_template(
    body: SlotTemplateCreateRequest,
    current_user: CurrentUser = Depends(require_owner),
):
    supabase = get_supabase()

    ground = (
        supabase.table("grounds")
        .select("id")
        .eq("id", body.ground_id)
        .eq("tenant_id", current_user.tenant_id)
        .single()
        .execute()
    )
    if not ground.data:
        raise HTTPException(status_code=404, detail="Ground not found")

    result = (
        supabase.table("slot_templates")
        .insert({
            "tenant_id": current_user.tenant_id,
            "ground_id": body.ground_id,
            "start_time": str(body.start_time),
            "end_time": str(body.end_time),
            "days_of_week": body.days_of_week,
            "is_active": True,
        })
        .execute()
    )

    row = result.data[0]
    return SlotTemplateResponse(
        id=row["id"],
        ground_id=row["ground_id"],
        start_time=row["start_time"],
        end_time=row["end_time"],
        days_of_week=row["days_of_week"],
        is_active=row["is_active"],
    )


@router.get("/availability", response_model=AvailabilityResponse)
async def get_slot_availability(
    ground_id: str = Query(...),
    date: date_type = Query(...),
    current_user: CurrentUser = Depends(require_staff),
):
    return get_availability(
        ground_id=ground_id,
        target_date=date,
        tenant_id=current_user.tenant_id,
    )