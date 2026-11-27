from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TemplateDeploymentExecutionContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    deployment_id: str
    template_id: str
    deployment_name: str
    runtime_deployment_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    secrets: dict[str, str] = Field(default_factory=dict)
