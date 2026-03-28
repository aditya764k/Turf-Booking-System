from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.routers import auth,tenants,grounds,slots,bookings

settings = get_settings()

app = FastAPI(
    title = settings.app_name,
    description = "White-label turf management platform API",
    version = "0.1.0",
    docs_url = "/docs" if settings.app_env == "development" else None,
    redoc_url = None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.app_env == "development" else [
        "https://your-production-domain.com",
        "https://*.your-production-domain.com",
    ],
    allow_credentials = True,
    allow_methods = ["*"],
    allow_headers = ["*"],
)


app.include_router(auth.router)
app.include_router(tenants.router)
app.include_router(grounds.router)
app.include_router(slots.router)
app.include_router(bookings.router)



@app.get("/health")
async def health_check():

    return{"status" : "ok", "app" : settings.app_name, "env" : settings.app_env}

