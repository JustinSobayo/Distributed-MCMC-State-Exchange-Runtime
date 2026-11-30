from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

class VariogramParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    major_range: float = Field(gt=0, allow_inf_nan=False)
    minor_range: float = Field(gt=0, allow_inf_nan=False)
    azimuth: float = Field(ge=0, lt=360, allow_inf_nan=False)
    sill: float = Field(gt=0, allow_inf_nan=False)
    nugget: float = Field(ge=0, allow_inf_nan=False)
    vtype: Literal["exponential", "gaussian", "spherical", "matern"]
    s: float | None = Field(default=None, gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_smoothness(self):
        if self.vtype == "matern" and self.s is None:
            raise ValueError("Matérn requires smoothness parameter 's'")
        if self.vtype != "matern" and self.s is not None:
            raise ValueError("'s' applies only to Matérn")
        return self

class SGSParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    radius: float = Field(gt=0, allow_inf_nan=False)
    num_points: int = Field(strict=True, ge=1)
    variogram: VariogramParameters

class MCMCParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    n_iterations: int = Field(strict=True, ge=2)
    num_batches: int = Field(default=1, strict=True, ge=1)

class PTParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    n_iterations: int = Field(strict=True, ge=2)
    rounds: int = Field(strict=True, ge=1)
    temperatures: list[float] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def validate_temperatures(self):
        import math
        if not all(math.isfinite(t) and t >= 1 for t in self.temperatures):
            raise ValueError("Temperatures must be finite and at least 1")
        if self.temperatures[0] != 1 or any(a >= b for a,b in zip(self.temperatures, self.temperatures[1:])):
            raise ValueError("Temperatures must start at 1 and strictly increase")
        return self


class ExperimentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preparation_id: UUID
    method: Literal["sgs", "mcmc", "pt"]
    random_seed: int = Field(strict=True, ge=0, le=4294967295)
    name: str = Field(min_length=1, max_length=100)

    parameters: SGSParameters | MCMCParameters | PTParameters

    @model_validator(mode="after")
    def validate_method_parameters(self):
        expected = {"sgs": SGSParameters, "mcmc": MCMCParameters, "pt": PTParameters}[self.method]
        if isinstance(self.parameters, PTParameters) and self.random_seed > 4294967295 - len(self.parameters.temperatures):
            raise ValueError("Seed leaves insufficient space for replica seed offsets")
        if not isinstance(self.parameters, expected):
            raise ValueError(
                f"Parameters do not match method '{self.method}'"
            )
        return self