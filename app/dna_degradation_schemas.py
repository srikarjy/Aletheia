from pydantic import BaseModel, Field, field_validator


class DNADegenerationRequest(BaseModel):
    sequence: str = Field(..., min_length=1, max_length=100_000)
    k: int = Field(3, ge=1, le=64)
    stride: int = Field(1, ge=1, le=64)
    max_tokens: int = Field(2048, ge=1, le=100_000)

    @field_validator("sequence")
    @classmethod
    def normalize_sequence(cls, value: str) -> str:
        value = "".join(value.split()).upper()
        if not value:
            raise ValueError("sequence cannot be empty")
        return value


class DNADegenerationResponse(BaseModel):
    sequence_length: int
    normalized_sequence: str
    configuration: dict
    stages: list[dict]
    loss_points: list[str]
    claim_boundary: str
