from datetime import datetime, timezone
import re
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from email_validator import EmailNotValidError, validate_email
from pydantic import BeforeValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .rbac_catalog import CUSTOM_ROLE_FORBIDDEN_PERMISSIONS, PERMISSION_DESCRIPTIONS


def _normalize_email(value):
    return value.strip().lower() if isinstance(value, str) else value


NormalizedEmail = Annotated[EmailStr, BeforeValidator(_normalize_email)]


def _validate_password_strength(value: str) -> str:
    if not value.strip():
        raise ValueError("Password cannot contain only whitespace")
    if not (any(character.islower() for character in value)
            and any(character.isupper() for character in value)
            and any(character.isdigit() for character in value)
            and any(not character.isalnum() and not character.isspace() for character in value)):
        raise ValueError("Password must include uppercase and lowercase letters, a number, and a symbol")
    return value


class ApplicationCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: NormalizedEmail
    phone: str | None = Field(default=None, max_length=40)
    academic_program: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=40)
    interest: str | None = Field(default=None, max_length=120)
    motivation: str | None = Field(default=None, max_length=3000)
    experience: str | None = Field(default=None, max_length=2000)
    privacy_agreement: bool

    @field_validator("full_name", "phone", "academic_program", "semester", "interest", "motivation", "experience")
    @classmethod
    def strip_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        if not value:
            return None
        return value

    @field_validator("full_name")
    @classmethod
    def require_name(cls, value):
        if value is None or len(value) < 2:
            raise ValueError("Full name must contain at least two non-space characters")
        return value

    @field_validator("privacy_agreement")
    @classmethod
    def require_consent(cls, value):
        if not value:
            raise ValueError("Privacy agreement is required")
        return value


class ContactCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str
    subject: str = Field(min_length=3, max_length=180)
    message: str = Field(min_length=15, max_length=5000)
    website: str = Field(default="", max_length=200)
    submit_token: str = Field(min_length=30, max_length=200)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_contact_email(cls, value):
        if not isinstance(value, str):
            raise ValueError("Please enter a valid email address.")
        try:
            return validate_email(value.strip(), check_deliverability=False).normalized.lower()
        except EmailNotValidError as exc:
            raise ValueError("Please enter a valid email address.") from exc

    @field_validator("full_name", "subject", "message")
    @classmethod
    def strip_text(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("This field cannot contain only whitespace")
        return value

    @field_validator("full_name", "subject")
    @classmethod
    def normalize_single_line(cls, value):
        return re.sub(r"\s+", " ", value)

    @field_validator("full_name")
    @classmethod
    def validate_contact_name(cls, value):
        if not _contact_text_is_meaningful(value, minimum_letters=2):
            raise ValueError("Please enter a valid name.")
        return value

    @field_validator("subject")
    @classmethod
    def validate_contact_subject(cls, value):
        if not _contact_text_is_meaningful(value, minimum_letters=3):
            raise ValueError("Please enter a meaningful subject.")
        return value

    @field_validator("message")
    @classmethod
    def validate_contact_message(cls, value):
        if len(value) < 15:
            raise ValueError("Please enter a message with at least 15 characters.")
        if not _contact_text_is_meaningful(value, minimum_letters=8):
            raise ValueError("Please enter a meaningful message.")
        return value

    @field_validator("website")
    @classmethod
    def normalize_honeypot(cls, value):
        return value.strip()


def _contact_text_is_meaningful(value: str, minimum_letters: int) -> bool:
    compact = re.sub(r"\s+", "", value).casefold()
    letters = [character for character in value if character.isalpha()]
    if len(letters) < minimum_letters:
        return False
    if re.search(r"(.)\1{5,}", compact):
        return False
    if re.search(r"([a-z0-9]{1,4})(?:\s*\1){4,}", value.casefold()):
        return False
    if any(len(word) >= 32 and word.isalnum() for word in value.split()):
        return False
    if len(letters) >= 16 and len(set(character.casefold() for character in letters)) <= 2:
        return False
    return True


class LoginRequest(BaseModel):
    login_id: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_login_field(cls, values):
        if isinstance(values, dict) and "login_id" not in values and "email" in values:
            return {**values, "login_id": values["email"]}
        return values

    @field_validator("login_id")
    @classmethod
    def strip_login_identifier(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Enter your User ID")
        return value


class MfaLoginVerify(BaseModel):
    challenge_token: str = Field(min_length=40, max_length=200)
    code: str = Field(min_length=6, max_length=32)

    @field_validator("challenge_token", "code")
    @classmethod
    def strip_mfa_value(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("This value cannot be empty")
        return value


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)

    _validate_new_password = field_validator("new_password")(_validate_password_strength)


class MemberRegistrationCreate(BaseModel):
    email: NormalizedEmail
    password: str = Field(min_length=12, max_length=256)
    display_name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    academic_program: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=40)

    @field_validator("display_name", "phone", "academic_program", "semester")
    @classmethod
    def strip_registration_profile(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None

    @field_validator("display_name")
    @classmethod
    def require_display_name(cls, value):
        if value is None or len(value) < 2:
            raise ValueError("Display name must contain at least two non-space characters")
        return value


class MemberProfileUpdate(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    academic_program: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=40)

    @field_validator("display_name", "phone", "academic_program", "semester")
    @classmethod
    def strip_profile_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None

    @field_validator("display_name")
    @classmethod
    def require_profile_name(cls, value):
        if value is None or len(value) < 2:
            raise ValueError("Display name must contain at least two non-space characters")
        return value


class PasswordResetRequest(BaseModel):
    email: NormalizedEmail


class PasswordResetComplete(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)

    _validate_new_password = field_validator("new_password")(_validate_password_strength)


class ApplicationStatusUpdate(BaseModel):
    status: Literal["pending", "approved", "rejected", "information_requested"]
    internal_note: str | None = Field(default=None, max_length=3000)


class ContactStatusUpdate(BaseModel):
    status: Literal["unread", "read", "replied", "archived"]


class ContactReplyCreate(BaseModel):
    body: str = Field(min_length=2, max_length=5000)


class SupportTicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=180)
    category: Literal["account", "membership", "event", "technical", "billing", "other"]
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    message: str = Field(min_length=10, max_length=5000)
    email: NormalizedEmail | None = None

    @field_validator("subject", "message")
    @classmethod
    def strip_support_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot contain only whitespace")
        return value


class SupportTicketReplyCreate(BaseModel):
    body: str = Field(min_length=2, max_length=5000)
    internal: bool = False

    @field_validator("body")
    @classmethod
    def strip_reply(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Reply cannot be empty")
        return value


class SupportTicketUpdate(BaseModel):
    status: Literal["open", "in_progress", "waiting", "resolved", "closed"] | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    assigned_to: int | None = Field(default=None, ge=1)


class NavigationItem(BaseModel):
    label: str = Field(min_length=1, max_length=50)
    url: str = Field(min_length=1, max_length=1000)
    visible: bool = True

    @field_validator("label")
    @classmethod
    def normalize_navigation_label(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Navigation labels cannot contain only whitespace")
        return value

    @field_validator("url")
    @classmethod
    def validate_navigation_url(cls, value):
        value = value.strip()
        if not value or any(character.isspace() for character in value):
            raise ValueError("Navigation URLs must not be empty or contain whitespace")
        if value.startswith("/") and not value.startswith("//") and "\\" not in value:
            return value
        parsed = urlparse(value)
        if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
            return value
        raise ValueError("Navigation URLs must use HTTPS or a root-relative path")


class SiteSettingsUpdate(BaseModel):
    site_name: str = Field(min_length=2, max_length=120)
    site_tagline: str = Field(min_length=2, max_length=240)
    primary_color: str = Field(default="#10234e", pattern=r"^#[0-9a-fA-F]{6}$")
    accent_color: str = Field(default="#d5a53e", pattern=r"^#[0-9a-fA-F]{6}$")
    navigation_items: list[NavigationItem] | None = Field(default=None, max_length=12)
    logo_url: str | None = Field(default="/assets/logo.jpeg", max_length=1000)
    contact_email: NormalizedEmail | None = None
    contact_phone: str | None = Field(default=None, max_length=40)
    contact_address: str | None = Field(default=None, max_length=240)
    footer_description: str = Field(default="Official website of CCRC Economics And Business Society club. Learn practical skills, share ideas and build confidence alongside your peers.", min_length=2, max_length=1000)
    footer_copyright: str = Field(default="© {year} Economics And Business Society. All rights reserved.", min_length=2, max_length=240)
    footer_navigation_heading: str = Field(default="Navigation", min_length=1, max_length=80)
    footer_contact_heading: str = Field(default="Get in touch", min_length=1, max_length=80)
    footer_credit_text: str = Field(default="Designed and developed by Aaditya Kumar Pandey", min_length=1, max_length=240)
    footer_credit_url: str | None = Field(default="https://www.instagram.com/aadi_32121/", max_length=1000)
    footer_links: list[NavigationItem] | None = Field(default=None, max_length=8)
    facebook_url: str | None = Field(default="https://www.facebook.com/share/195ZUF37Gx/", max_length=1000)
    instagram_url: str | None = Field(default="https://www.instagram.com/ccrc_ebs/", max_length=1000)
    college_url: str | None = Field(default="https://ccrc.edu.np/", max_length=1000)
    college_logo_url: str | None = Field(default="/assets/CCRCLogo.webp", max_length=1000)

    @field_validator("site_name", "site_tagline")
    @classmethod
    def strip_required_setting(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("This setting cannot contain only whitespace")
        return value

    @field_validator("primary_color", "accent_color")
    @classmethod
    def normalize_brand_color(cls, value):
        return value.lower()

    @field_validator("navigation_items")
    @classmethod
    def require_unique_navigation_labels(cls, value):
        if value is None:
            return value
        labels = [item.label.casefold() for item in value]
        if len(labels) != len(set(labels)):
            raise ValueError("Navigation labels must be unique")
        return value

    @field_validator("footer_links")
    @classmethod
    def require_unique_footer_labels(cls, value):
        if value is None:
            return value
        labels = [item.label.casefold() for item in value]
        if len(labels) != len(set(labels)):
            raise ValueError("Footer link labels must be unique")
        return value

    @field_validator("contact_phone", "contact_address")
    @classmethod
    def strip_optional_setting(cls, value):
        if value is None:
            return None
        return value.strip() or None

    @field_validator("footer_description", "footer_copyright", "footer_navigation_heading", "footer_contact_heading", "footer_credit_text")
    @classmethod
    def strip_footer_text(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("This setting cannot contain only whitespace")
        return value

    @field_validator("logo_url", "college_logo_url")
    @classmethod
    def validate_site_setting_image_url(cls, value):
        return _validate_public_url(value)

    @field_validator("facebook_url", "instagram_url", "college_url")
    @classmethod
    def validate_site_setting_link(cls, value):
        if value is None or value == "":
            return None
        if any(character.isspace() for character in value) or "\\" in value:
            raise ValueError("Public links must not contain whitespace or backslashes")
        parsed = urlparse(value)
        if value.startswith("/") and not value.startswith("//") and "\\" not in value:
            return value
        if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
            return value
        raise ValueError("Public links must use HTTPS or a root-relative path")

    @field_validator("footer_credit_url")
    @classmethod
    def validate_footer_credit_link(cls, value):
        if value is None or value == "":
            return None
        if any(character.isspace() for character in value) or "\\" in value:
            raise ValueError("Public links must not contain whitespace or backslashes")
        parsed = urlparse(value)
        if value.startswith("/") and not value.startswith("//"):
            return value
        if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
            return value
        raise ValueError("Public links must use HTTPS or a root-relative path")


def _validate_public_url(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if any(character.isspace() for character in value) or "\\" in value:
        raise ValueError("URLs must not contain whitespace or backslashes")
    parsed = urlparse(value)
    if value.startswith("/") and not value.startswith("//"):
        return value
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("URL must use HTTPS or be a root-relative path")
    return value


HOME_PAGE_SECTION_KEYS = (
    "hero", "intro", "values", "stats", "events", "news", "patron", "members", "gallery", "join", "contact",
)


class HomepageCard(BaseModel):
    title: str = Field(default="", max_length=180)
    body: str = Field(default="", max_length=3000)
    image_url: str | None = Field(default=None, max_length=1000)
    image_alt: str = Field(default="", max_length=240)
    metric: Literal["members", "events", "gallery", "manual"] | None = None

    @field_validator("title", "body", "image_alt")
    @classmethod
    def trim_homepage_card_text(cls, value):
        return value.strip()

    @field_validator("image_url")
    @classmethod
    def validate_homepage_card_image_url(cls, value):
        return _validate_public_url(value)


class HomepageSection(BaseModel):
    key: Literal["hero", "intro", "values", "stats", "events", "news", "patron", "members", "gallery", "join", "contact"]
    visible: bool = True
    order: int = Field(ge=0, le=10000)
    layout: Literal["standard", "centered", "split"] = "standard"
    eyebrow: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=240)
    body: str = Field(default="", max_length=10000)
    image_url: str | None = Field(default=None, max_length=1000)
    image_alt: str = Field(default="", max_length=240)
    primary_cta_label: str = Field(default="", max_length=80)
    primary_cta_url: str | None = Field(default=None, max_length=1000)
    secondary_cta_label: str = Field(default="", max_length=80)
    secondary_cta_url: str | None = Field(default=None, max_length=1000)
    cards: list[HomepageCard] = Field(default_factory=list, max_length=8)

    @field_validator("eyebrow", "title", "body", "image_alt", "primary_cta_label", "secondary_cta_label")
    @classmethod
    def trim_homepage_text(cls, value):
        return value.strip()

    @field_validator("image_url")
    @classmethod
    def validate_homepage_image_url(cls, value):
        return _validate_public_url(value)

    @field_validator("primary_cta_url", "secondary_cta_url")
    @classmethod
    def validate_homepage_cta_url(cls, value):
        if value is None or value == "":
            return None
        if any(character.isspace() for character in value) or "\\" in value:
            raise ValueError("CTA links must not contain whitespace or backslashes")
        if value.startswith("/") and not value.startswith("//"):
            return value
        if value.startswith("#") and re.fullmatch(r"#[A-Za-z][A-Za-z0-9_-]{0,80}", value):
            return value
        parsed = urlparse(value)
        if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
            return value
        raise ValueError("CTA links must use HTTPS, a root-relative path, or a page anchor")


class HomepageUpdate(BaseModel):
    sections: list[HomepageSection] = Field(min_length=1, max_length=len(HOME_PAGE_SECTION_KEYS))

    @field_validator("sections")
    @classmethod
    def require_supported_homepage_sections_once(cls, value):
        keys = [section.key for section in value]
        if len(keys) != len(set(keys)):
            raise ValueError("A homepage section may only be included once")
        if not set(keys).issubset(HOME_PAGE_SECTION_KEYS):
            raise ValueError("Homepage content contains an unsupported section")
        return value


class MemberCreate(BaseModel):
    bs_year: int | None = Field(default=None, ge=2000, le=2200)
    full_name: str = Field(min_length=2, max_length=120)
    position: str = Field(min_length=2, max_length=120)
    biography: str | None = Field(default=None, max_length=3000)
    academic_program: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=40)
    photo_url: str | None = Field(default=None, max_length=1000)
    email: NormalizedEmail | None = None
    phone: str | None = Field(default=None, max_length=40)
    public_contact: bool = False
    social_links: dict[str, str] = Field(default_factory=dict)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0, le=10000)

    @field_validator("full_name", "position", "biography", "academic_program", "semester", "phone")
    @classmethod
    def strip_member_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None

    @field_validator("photo_url")
    @classmethod
    def validate_photo_url(cls, value):
        return _validate_public_url(value)

    @field_validator("social_links")
    @classmethod
    def validate_social_links(cls, value: dict[str, Any]):
        if len(value) > 10:
            raise ValueError("At most ten social links may be supplied")
        for label, url in value.items():
            if not label.strip() or len(label) > 40 or not isinstance(url, str):
                raise ValueError("Social links must have short labels and URL values")
            _validate_public_url(url)
        return value


class MemberYearCreate(BaseModel):
    bs_year: int = Field(ge=2000, le=2200)
    make_active: bool = False


class EventCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=5000)
    starts_at: datetime
    ends_at: datetime | None = None
    event_category: str = Field(default="General", min_length=2, max_length=100)
    scheduled_at: datetime | None = None
    time_label: str | None = Field(default=None, max_length=100)
    location: str = Field(min_length=2, max_length=180)
    image_url: str | None = Field(default=None, max_length=1000)
    capacity: int | None = Field(default=None, gt=0, le=100000)
    registration_open: bool = False
    status: Literal["draft", "published", "archived"] = "draft"

    @field_validator("title", "location", "time_label")
    @classmethod
    def strip_event_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None

    @field_validator("event_category")
    @classmethod
    def strip_event_category(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Event category cannot contain only whitespace")
        return value

    @field_validator("description")
    @classmethod
    def strip_event_description(cls, value):
        return value.strip()

    @field_validator("starts_at", "ends_at", "scheduled_at")
    @classmethod
    def normalize_event_datetime(cls, value):
        if value is None:
            return value
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, value):
        return _validate_public_url(value)

    @field_validator("ends_at")
    @classmethod
    def validate_event_range(cls, value, info):
        starts_at = info.data.get("starts_at")
        if value is not None and starts_at is not None and value <= starts_at:
            raise ValueError("Event end must be later than its start")
        return value


class EventRegistrationCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: NormalizedEmail
    class_name: str = Field(alias="class", min_length=1, max_length=80)
    section: str = Field(min_length=1, max_length=80)
    stream: Literal["Science", "Management", "Law", "Humanities"]
    phone: str | None = Field(default=None, max_length=40)

    @field_validator("full_name", "phone")
    @classmethod
    def strip_registration_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None

    @field_validator("class_name", "section")
    @classmethod
    def require_registration_group(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty")
        return value


class EventRegistrationStatusUpdate(BaseModel):
    status: Literal["registered", "cancelled"]


class EventTaskCreate(BaseModel):
    assignee_id: int = Field(gt=0)
    title: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=3000)
    due_at: datetime | None = None

    @field_validator("title", "description")
    @classmethod
    def strip_task_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None

    @field_validator("title")
    @classmethod
    def require_task_title(cls, value):
        if value is None or len(value) < 2:
            raise ValueError("Task title must contain at least two non-space characters")
        return value

    @field_validator("due_at")
    @classmethod
    def normalize_task_due_at(cls, value):
        if value is None:
            return value
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class EventAssignmentCreate(BaseModel):
    user_id: int = Field(gt=0)


class EventTaskStatusUpdate(BaseModel):
    status: Literal["open", "in_progress", "completed"]


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=3000)

    @field_validator("note")
    @classmethod
    def strip_approval_note(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None


class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    summary: str | None = Field(default=None, max_length=500)
    body: str = Field(min_length=3, max_length=10000)
    category: str = Field(default="News", min_length=2, max_length=100)
    cover_image_url: str | None = Field(default=None, max_length=1000)
    status: Literal["draft", "published"] = "draft"
    is_featured: bool = False
    scheduled_at: datetime | None = None

    @field_validator("title", "summary", "body", "category")
    @classmethod
    def strip_announcement_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None

    @field_validator("cover_image_url")
    @classmethod
    def validate_cover_image_url(cls, value):
        return _validate_public_url(value)

    @field_validator("scheduled_at")
    @classmethod
    def normalize_schedule(cls, value):
        if value is None:
            return value
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class SiteContentCreate(BaseModel):
    section: Literal["home", "about", "events", "members", "gallery", "news", "contact", "join", "technology"]
    content_type: Literal["section", "article", "notice", "card", "hero"] = "section"
    title: str = Field(min_length=2, max_length=180)
    body: str = Field(min_length=2, max_length=10000)
    image_url: str | None = Field(default=None, max_length=1000)
    sort_order: int = Field(default=0, ge=0, le=10000)
    is_published: bool = False

    @field_validator("content_type")
    @classmethod
    def require_home_hero_placement(cls, value, info):
        if value == "hero" and info.data.get("section") != "home":
            raise ValueError("Hero content can only be placed on the home page")
        return value

    @field_validator("title", "body")
    @classmethod
    def strip_site_content_text(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("This field cannot contain only whitespace")
        return value

    @field_validator("image_url")
    @classmethod
    def validate_site_content_image_url(cls, value):
        return _validate_public_url(value)


class GalleryCreate(BaseModel):
    type: Literal["photo", "video"]
    title: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=3000)
    media_url: str = Field(min_length=1, max_length=1000)
    thumbnail_url: str | None = Field(default=None, max_length=1000)
    category: str | None = Field(default=None, max_length=100)
    is_featured: bool = False
    is_published: bool = False

    @field_validator("title", "description", "category")
    @classmethod
    def strip_gallery_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        return value or None

    @field_validator("media_url")
    @classmethod
    def validate_media_url(cls, value, info):
        value = value.strip()
        if not value:
            raise ValueError("Media URL cannot be empty")
        _validate_public_url(value)
        if info.data.get("type") == "video":
            path = urlparse(value).path.lower()
            if not path.endswith((".mp4", ".webm", ".ogg")):
                raise ValueError("Videos must use a direct MP4, WebM, or Ogg media URL")
        return value

    @field_validator("thumbnail_url")
    @classmethod
    def validate_thumbnail_url(cls, value):
        return _validate_public_url(value)


class GalleryCategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)

    @field_validator("name")
    @classmethod
    def strip_category_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Category name cannot contain only whitespace")
        return value


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: NormalizedEmail
    role: str


class AdminUserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    login_id: str = Field(min_length=1, max_length=40)
    email: NormalizedEmail | None = None
    role: Literal["administrator", "bod_member", "member"]
    permanent_password: str = Field(min_length=12, max_length=256)

    @field_validator("name")
    @classmethod
    def normalize_account_name(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Name must contain at least two non-space characters")
        return value

    @field_validator("login_id")
    @classmethod
    def normalize_login_id(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9]{1,40}", value):
            raise ValueError("User ID must contain only letters and numbers")
        return value

    @field_validator("permanent_password")
    @classmethod
    def require_non_whitespace_password(cls, value):
        return _validate_password_strength(value)


class AdminUserPasswordChange(BaseModel):
    new_password: str = Field(min_length=12, max_length=256)
    revoke_sessions: bool = True

    _validate_new_password = field_validator("new_password")(_validate_password_strength)


class AdminUserUpdate(BaseModel):
    role: str = Field(min_length=2, max_length=30, pattern=r"^[a-z][a-z0-9_]{1,29}$")
    is_active: bool


class CustomRolePermissions(BaseModel):
    permissions: list[str] = Field(default_factory=list, max_length=len(PERMISSION_DESCRIPTIONS))

    @field_validator("permissions")
    @classmethod
    def validate_permissions(cls, permissions: list[str]) -> list[str]:
        if len(permissions) != len(set(permissions)):
            raise ValueError("A permission may only be selected once")
        unknown = set(permissions) - PERMISSION_DESCRIPTIONS.keys()
        if unknown:
            raise ValueError("One or more permissions are not in the permission catalog")
        restricted = set(permissions) & CUSTOM_ROLE_FORBIDDEN_PERMISSIONS
        if restricted:
            raise ValueError("This permission is reserved for a built-in role")
        return permissions


class CustomRoleCreate(CustomRolePermissions):
    label: str = Field(min_length=2, max_length=80)

    @field_validator("label")
    @classmethod
    def strip_label(cls, label: str) -> str:
        label = label.strip()
        if len(label) < 2:
            raise ValueError("Role name must contain at least two characters")
        return label


class CustomRoleUpdate(CustomRoleCreate):
    pass
