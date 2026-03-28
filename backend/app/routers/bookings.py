from fastapi import APIRouter, HTTPException, status, Depends, Query
from datetime import date as date_type
from app.models.schemas import BookingCreateRequest, BookingResponse, CurrentUser
from app.services.supabase import get_supabase
from app.dependencies import require_staff, require_owner

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("/", response_model=BookingResponse)
async def create_booking(
    body: BookingCreateRequest,
    current_user: CurrentUser = Depends(require_staff),
):
    """
    Creates a manual booking — the caretaker's core action.

    The unique constraint on (ground_id, slot_template_id, booking_date)
    in the DB means if two requests arrive simultaneously for the same slot,
    one will succeed and one will get a unique constraint violation.
    We catch that and return a clean 409 Conflict.
    """
    supabase = get_supabase()

    try:
        result = (
            supabase.table("bookings")
            .insert({
                "tenant_id": current_user.tenant_id,
                "ground_id": body.ground_id,
                "slot_template_id": body.slot_template_id,
                "booked_by": current_user.user_id,
                "customer_name": body.customer_name,
                "customer_phone": body.customer_phone,
                "booking_date": str(body.booking_date),
                "status": "confirmed",
                "amount_paid": body.amount_paid,
                "payment_ref": body.payment_ref,
                "source": "manual",
            })
            .execute()
        )
    except Exception as e:
        error_str = str(e).lower()
        if "unique" in error_str or "duplicate" in error_str:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This slot is already booked for the selected date",
            )
        raise HTTPException(status_code=500, detail=f"Booking failed: {str(e)}")

    return BookingResponse.from_db(result.data[0])


@router.get("/", response_model=list[BookingResponse])
async def list_bookings(
    date: date_type = Query(...),
    ground_id: str = Query(None),
    current_user: CurrentUser = Depends(require_staff),
):
    """
    Lists bookings for a date. Optionally filter by ground.
    Used by caretakers to see today's bookings.
    """
    supabase = get_supabase()

    query = (
        supabase.table("bookings")
        .select("*")
        .eq("tenant_id", current_user.tenant_id)
        .eq("booking_date", str(date))
        .neq("status", "cancelled")
    )

    if ground_id:
        query = query.eq("ground_id", ground_id)

    result = query.order("created_at").execute()
    return [BookingResponse.from_db(row) for row in result.data]


@router.patch("/{booking_id}/cancel")
async def cancel_booking(
    booking_id: str,
    current_user: CurrentUser = Depends(require_staff),
):
    """
    Cancels a booking — frees up the slot.
    Both owners and caretakers can cancel.
    """
    supabase = get_supabase()

    result = (
        supabase.table("bookings")
        .update({"status": "cancelled"})
        .eq("id", booking_id)
        .eq("tenant_id", current_user.tenant_id)
        .execute()
    )

    if not result.data:
        raise HTTPException(status_code=404, detail="Booking not found")

    return {"message": "Booking cancelled"}


@router.get("/revenue/summary")
async def revenue_summary(
    current_user: CurrentUser = Depends(require_owner),
):
    """
    Owner-only: revenue totals. Only owners can see financial data.
    Returns today, this week, this month totals.
    """
    supabase = get_supabase()

    result = (
        supabase.table("bookings")
        .select("amount_paid, booking_date, status, source")
        .eq("tenant_id", current_user.tenant_id)
        .neq("status", "cancelled")
        .execute()
    )

    from datetime import date, timedelta
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    total_all = sum(b["amount_paid"] for b in result.data)
    total_month = sum(
        b["amount_paid"] for b in result.data
        if b["booking_date"] >= str(month_start)
    )
    total_week = sum(
        b["amount_paid"] for b in result.data
        if b["booking_date"] >= str(week_start)
    )
    total_today = sum(
        b["amount_paid"] for b in result.data
        if b["booking_date"] == str(today)
    )

    def to_rupees(paise: int) -> str:
        return f"Rs.{paise / 100:.2f}"

    return {
        "today": {"paise": total_today, "display": to_rupees(total_today)},
        "this_week": {"paise": total_week, "display": to_rupees(total_week)},
        "this_month": {"paise": total_month, "display": to_rupees(total_month)},
        "all_time": {"paise": total_all, "display": to_rupees(total_all)},
        "total_bookings": len(result.data),
    }