from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional, Literal
from datetime import date, time
from uuid import UUID


# ─── Auth ────────────────────────────────────────────────────────────────────

class SignUpRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    # tenant_slug tells us which turf this user belongs to
    # A caretaker signing up provides the turf's slug
    tenant_slug: str
    role: Literal["owner", "caretaker"] = "caretaker"

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class SignInRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    user_id: str
    role: str
    tenant_id: str
    tenant_name: str


# ─── Current user (extracted from JWT by dependency) ─────────────────────────

class CurrentUser(BaseModel):
    """
    This is NOT a DB model — it's the object your dependency injects
    into every protected route. It carries everything the route needs
    to know about who is making the request.
    """
    user_id: str
    tenant_id: str
    role: Literal["owner", "caretaker"]
    email: str


# ─── Tenant ───────────────────────────────────────────────────────────────────

class TenantOnboardRequest(BaseModel):
    name: str                        # "Green Park Turf"
    slug: str                        # "greenpark" → greenpark.yourapp.com
    owner_email: EmailStr
    owner_password: str
    owner_full_name: str
    timezone: str = "Asia/Kolkata"
    primary_color: str = "#16a34a"

    @field_validator("slug")
    @classmethod
    def slug_format(cls, v: str) -> str:
        import re
        if not re.match(r'^[a-z0-9-]+$', v):
            raise ValueError("Slug must be lowercase letters, numbers, and hyphens only")
        return v


class TenantResponse(BaseModel):
    id: str
    name: str
    slug: str
    primary_color: str
    timezone: str
    plan: str


# ─── Grounds ──────────────────────────────────────────────────────────────────

class GroundCreateRequest(BaseModel):
    name: str                        # "Court A", "Football Ground 1"
    sport_type: Optional[str] = None # "cricket", "football", "badminton"
    price_per_slot: int              # in PAISE — ₹500 = 50000

    @field_validator("price_per_slot")
    @classmethod
    def price_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("Price must be positive")
        return v


class GroundResponse(BaseModel):
    id: str
    tenant_id: str
    name: str
    sport_type: Optional[str]
    price_per_slot: int              # paise
    price_display: str               # "₹500.00" — computed field
    is_active: bool

    @classmethod
    def from_db(cls, row: dict) -> "GroundResponse":
        return cls(
            **row,
            price_display=f"₹{row['price_per_slot'] / 100:.2f}"
        )


# ─── Slot Templates ───────────────────────────────────────────────────────────

VALID_DAYS = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}

class SlotTemplateCreateRequest(BaseModel):
    ground_id: str
    start_time: time                 # "06:00:00"
    end_time: time                   # "07:00:00"
    days_of_week: list[str]          # ["Mon", "Tue", "Sat", "Sun"]

    @field_validator("days_of_week")
    @classmethod
    def valid_days(cls, v: list[str]) -> list[str]:
        invalid = set(v) - VALID_DAYS
        if invalid:
            raise ValueError(f"Invalid days: {invalid}. Use Mon/Tue/Wed/Thu/Fri/Sat/Sun")
        return v

    @field_validator("end_time")
    @classmethod
    def end_after_start(cls, v: time, info) -> time:
        if "start_time" in info.data and v <= info.data["start_time"]:
            raise ValueError("end_time must be after start_time")
        return v


class SlotTemplateResponse(BaseModel):
    id: str
    ground_id: str
    start_time: str
    end_time: str
    days_of_week: list[str]
    is_active: bool


# ─── Bookings ─────────────────────────────────────────────────────────────────

class BookingCreateRequest(BaseModel):
    ground_id: str
    slot_template_id: str
    booking_date: date
    customer_name: str
    customer_phone: str
    amount_paid: int = 0             # paise — 0 means cash collected offline
    payment_ref: str = "cash"        # "cash" or Razorpay order id


class BookingResponse(BaseModel):
    id: str
    ground_id: str
    slot_template_id: str
    booking_date: str
    customer_name: str
    customer_phone: str
    status: str
    amount_paid: int
    amount_display: str
    source: str
    created_at: str

    @classmethod
    def from_db(cls, row: dict) -> "BookingResponse":
        return cls(
            **{k: str(v) for k, v in row.items()},
            amount_display=f"₹{row['amount_paid'] / 100:.2f}"
        )


# ─── Slot Availability (what the calendar uses) ───────────────────────────────

class SlotAvailability(BaseModel):
    """
    One slot on one specific date — either available or taken.
    This is computed, not stored in the DB.
    """
    slot_template_id: str
    ground_id: str
    start_time: str
    end_time: str
    date: str
    is_available: bool
    booking_id: Optional[str] = None  # set if is_available=False
    price_paise: int
    price_display: str


class AvailabilityResponse(BaseModel):
    ground_id: str
    date: str
    slots: list[SlotAvailability]