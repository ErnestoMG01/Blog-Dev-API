import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SectionType = Literal[
    "hero",
    "about",
    "tools",
    "skills",
    "projects",
    "events",
    "certifications",
    "blog",
    "contact",
    "custom",
]

UserRole = Literal["admin", "editor", "author"]


def _validate_hex_value(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    cleaned = value.strip()
    if not HEX_COLOR_RE.match(cleaned):
        raise ValueError(f"Color hexadecimal inválido: {cleaned}")
    return cleaned.lower()


class StyleOverride(BaseModel):
    background: str | None = None
    text: str | None = None
    accent: str | None = None

    @field_validator("background", "text", "accent")
    @classmethod
    def check_hex(cls, value: str | None) -> str | None:
        return _validate_hex_value(value)


class PortfolioThemeUpdate(BaseModel):
    palette: dict[str, str] | None = None
    site_meta: dict[str, Any] | None = None

    @field_validator("palette")
    @classmethod
    def validate_palette(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return None
        validated: dict[str, str] = {}
        for key, color in value.items():
            checked = _validate_hex_value(color)
            if checked:
                validated[key] = checked
        return validated


class PortfolioThemeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    palette: dict[str, str]
    site_meta: dict[str, Any]
    updated_at: datetime


class PortfolioSectionCreate(BaseModel):
    page_slug: str = Field(default="main", max_length=80)
    section_key: str | None = Field(default=None, max_length=100)
    section_type: SectionType = "custom"
    nav_label: str | None = Field(default=None, max_length=80)
    title: str = Field(min_length=1, max_length=255)
    is_visible: bool = True
    style_override: StyleOverride = Field(default_factory=StyleOverride)
    content_data: dict[str, Any] = Field(default_factory=dict)


class PortfolioSectionUpdate(BaseModel):
    page_slug: str | None = Field(default=None, max_length=80)
    nav_label: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    order_index: int | None = None
    is_visible: bool | None = None
    style_override: StyleOverride | None = None
    content_data: dict[str, Any] | None = None


class PortfolioSectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    page_slug: str
    section_key: str
    section_type: str
    nav_label: str | None
    title: str
    order_index: int
    is_visible: bool
    style_override: dict[str, Any]
    content_data: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ReorderSectionsRequest(BaseModel):
    ordered_ids: list[int] = Field(min_length=1)


class PortfolioPayloadOut(BaseModel):
    theme: PortfolioThemeOut
    sections: list[PortfolioSectionOut]


class ContactMessageCreate(BaseModel):
    sender_name: str = Field(min_length=2, max_length=140)
    sender_email: str = Field(min_length=5, max_length=200)
    subject: str = Field(default="Contacto desde Portafolio", max_length=200)
    message: str = Field(min_length=5, max_length=3000)
    website: str = Field(default="", max_length=100)  # Honeypot anti-spam field

    @field_validator("sender_email")
    @classmethod
    def check_email(cls, value: str) -> str:
        cleaned = value.strip()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Correo electrónico inválido")
        return cleaned.lower()


class ContactMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sender_name: str
    sender_email: str
    subject: str
    message: str
    status: str
    created_at: datetime


class AdminUserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    email: str = Field(min_length=5, max_length=200)
    role: UserRole = "editor"
    password: str = Field(min_length=6, max_length=128)

    @field_validator("email")
    @classmethod
    def check_user_email(cls, value: str) -> str:
        cleaned = value.strip()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Correo electrónico inválido")
        return cleaned.lower()


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    active: bool
    created_at: datetime
