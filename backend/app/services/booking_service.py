"""
Slot Availability Algorithm
─────────────────────────────
This is the most algorithmically interesting part of your backend.

The problem: given a ground and a date, return a list of ALL possible
slots with each slot marked as available or booked.

Why we don't store empty slots in the DB:
  If a turf has 16 slots/day × 365 days × 5 grounds = 29,200 rows/year
  just for empty slots. That's wasteful and makes querying slower.

What we do instead:
  1. Fetch slot_templates — the "schedule skeleton" (e.g. 6am-7am every day)
  2. Fetch bookings for that specific date — the "filled" slots
  3. Merge them: for each template, check if a booking exists for that date
  4. Return the combined list

This is a classic "sparse representation" pattern — store only what's
different from the default (empty), compute the full picture on demand.
"""

from datetime import date
from app.services.supabase import get_supabase
from app.models.schemas import SlotAvailability, AvailabilityResponse

# Day of week abbreviations — Python's weekday() returns 0=Monday
WEEKDAY_MAP = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}


def get_availability(
    ground_id: str,
    target_date: date,
    tenant_id: str,
) -> AvailabilityResponse:
    """
    Returns all slots for a ground on a specific date, each marked
    available or booked.

    Time complexity: O(T + B) where T = number of slot templates
    and B = number of bookings on that date. In practice T ≈ 16 and B ≤ 16.
    """
    supabase = get_supabase()
    day_abbr = WEEKDAY_MAP[target_date.weekday()]  # "Mon", "Tue", etc.

    # ── Step 1: Fetch active slot templates for this ground ──────────────────
    # We filter by tenant_id here even though RLS would do it anyway —
    # defence in depth, and it makes the query intent explicit.
    templates_result = (
        supabase.table("slot_templates")
        .select("id, start_time, end_time, days_of_week, grounds(price_per_slot)")
        .eq("ground_id", ground_id)
        .eq("tenant_id", tenant_id)
        .eq("is_active", True)
        .execute()
    )

    templates = templates_result.data  # list of template rows

    # ── Step 2: Filter templates to only those active on this day of week ────
    todays_templates = [
        t for t in templates
        if day_abbr in t["days_of_week"]
    ]

    if not todays_templates:
        return AvailabilityResponse(
            ground_id=ground_id,
            date=str(target_date),
            slots=[],
        )

    # ── Step 3: Fetch existing bookings for this ground on this date ─────────
    bookings_result = (
        supabase.table("bookings")
        .select("id, slot_template_id, status")
        .eq("ground_id", ground_id)
        .eq("booking_date", str(target_date))
        .neq("status", "cancelled")  # cancelled bookings free up the slot
        .execute()
    )

    # ── Step 4: Build a lookup dict of booked slot_template_ids ──────────────
    # Dict is O(1) lookup — much faster than scanning the list for each template
    # { slot_template_id: booking_id }
    booked_slots: dict[str, str] = {
        b["slot_template_id"]: b["id"]
        for b in bookings_result.data
    }

    # ── Step 5: Merge — for each template, check if it's booked ─────────────
    slots: list[SlotAvailability] = []
    for template in todays_templates:
        template_id = template["id"]
        booking_id = booked_slots.get(template_id)  # None if not booked
        price = template["grounds"]["price_per_slot"]

        slots.append(SlotAvailability(
            slot_template_id=template_id,
            ground_id=ground_id,
            start_time=template["start_time"],
            end_time=template["end_time"],
            date=str(target_date),
            is_available=booking_id is None,
            booking_id=booking_id,
            price_paise=price,
            price_display=f"₹{price / 100:.2f}",
        ))

    # Sort by start time so the calendar renders in order
    slots.sort(key=lambda s: s.start_time)

    return AvailabilityResponse(
        ground_id=ground_id,
        date=str(target_date),
        slots=slots,
    )