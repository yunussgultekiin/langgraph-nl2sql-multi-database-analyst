from fastapi import FastAPI
from pydantic import BaseModel

from app.settings import Settings

class HealthResponse(BaseModel):
    status: str
    service: str

class ServiceApplication:
    def __init__(self, name: str, settings: Settings) -> None:
        self.name = name
        self.settings = settings

    def build(self) -> FastAPI:
        application = FastAPI(title=f"SQL Analyst {self.name}")
        application.state.settings = self.settings
        application.add_api_route("/health", self.health, methods=["GET"], response_model=HealthResponse)
        return application

    async def health(self) -> HealthResponse:
        return HealthResponse(status="ok", service=self.name)

app = ServiceApplication("backend", Settings()).build()
