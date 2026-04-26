"""
app/models/tenant.py  —  Tenant data model.
"""
from dataclasses import dataclass, field
from typing import List


@dataclass
class TenantInput:
    """Validated input for creating a tenant."""
    name:     str
    metadata: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "TenantInput":
        return cls(
            name     = data.get("name", "").strip(),
            metadata = data.get("metadata", {}),
        )

    def validate(self) -> List[str]:
        errors = []
        if not self.name:
            errors.append("name is required and cannot be blank")
        return errors
