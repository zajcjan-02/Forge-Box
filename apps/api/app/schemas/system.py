from pydantic import BaseModel


class SystemInfoResponse(BaseModel):
    name: str
    stage: str
    version: str

