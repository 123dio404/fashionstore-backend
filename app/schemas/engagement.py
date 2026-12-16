from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


# --- CU-23: Tarjetas de Regalo (Gift Cards) ---

class GiftCardCreate(BaseModel):
    initial_balance: Decimal = Field(gt=0, le=50000)
    recipient_name: str | None = Field(default=None, max_length=120)
    recipient_email: str | None = Field(default=None, max_length=180)
    message: str | None = Field(default=None, max_length=500)
    design_theme: str = Field(default="elegante", max_length=30)
    expires_at: date | None = None
    code: str | None = Field(default=None, max_length=32)


class GiftCardValidateRequest(BaseModel):
    code: str = Field(min_length=3, max_length=32)
    subtotal: Decimal = Field(default=Decimal("0"), ge=0)


class GiftCardRedeemRequest(BaseModel):
    code: str = Field(min_length=3, max_length=32)
    amount: Decimal = Field(gt=0)
    note: str | None = None


class GiftCardTransactionResponse(ORMModel):
    id: int
    amount: Decimal
    tx_type: str
    note: str | None = None
    sale_id: int | None = None
    created_at: datetime


class GiftCardResponse(ORMModel):
    id: int
    tenant_id: int | None = None
    code: str
    initial_balance: Decimal
    current_balance: Decimal
    recipient_name: str | None = None
    recipient_email: str | None = None
    message: str | None = None
    design_theme: str
    status: str
    expires_at: date | None = None
    created_at: datetime
    transactions: list[GiftCardTransactionResponse] = []


class GiftCardValidationResponse(BaseModel):
    valid: bool
    code: str
    current_balance: Decimal
    applicable_amount: Decimal
    remaining_after_use: Decimal
    message: str


# --- CU-24: Lista de Deseos (Wishlist) y Alertas de Reposición ---

class WishlistAddRequest(BaseModel):
    product_id: int
    variant_id: int | None = None
    notify_on_restock: bool = False


class WishlistAlertUpdate(BaseModel):
    notify_on_restock: bool
    variant_id: int | None = None


class WishlistItemResponse(BaseModel):
    id: int
    product_id: int
    variant_id: int | None = None
    product_name: str
    brand: str | None = None
    price: Decimal
    image_url: str | None = None
    available_stock: int
    in_stock: bool
    notify_on_restock: bool
    notified_at: datetime | None = None
    created_at: datetime


# --- CU-25: Cupones y Tarjeta de Puntos (Fidelización) ---

class CouponCreate(BaseModel):
    code: str = Field(min_length=3, max_length=40)
    description: str | None = Field(default=None, max_length=255)
    discount_type: str = Field(default="percentage", pattern="^(percentage|fixed)$")
    discount_value: Decimal = Field(gt=0)
    min_purchase: Decimal = Field(default=Decimal("0"), ge=0)
    max_uses: int = Field(default=100, gt=0)
    expires_at: date | None = None
    is_active: bool = True


class CouponUpdate(BaseModel):
    description: str | None = None
    discount_type: str | None = Field(default=None, pattern="^(percentage|fixed)$")
    discount_value: Decimal | None = Field(default=None, gt=0)
    min_purchase: Decimal | None = Field(default=None, ge=0)
    max_uses: int | None = Field(default=None, gt=0)
    expires_at: date | None = None
    is_active: bool | None = None


class CouponResponse(ORMModel):
    id: int
    tenant_id: int | None = None
    code: str
    description: str | None = None
    discount_type: str
    discount_value: Decimal
    min_purchase: Decimal
    max_uses: int
    current_uses: int
    expires_at: date | None = None
    is_active: bool
    created_at: datetime


class CouponValidateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    subtotal: Decimal = Field(gt=0)


class CouponValidationResponse(BaseModel):
    valid: bool
    code: str
    discount_type: str
    discount_value: Decimal
    discount_amount: Decimal
    final_total: Decimal
    message: str


class LoyaltyTransactionResponse(ORMModel):
    id: int
    points: int
    tx_type: str
    description: str
    sale_id: int | None = None
    created_at: datetime


class LoyaltyAccountResponse(BaseModel):
    user_id: int
    user_name: str | None = None
    tenant_id: int | None = None
    points_balance: int
    lifetime_points: int
    tier: str
    next_tier: str | None = None
    points_to_next_tier: int
    progress_percent: int
    bs_value: Decimal
    transactions: list[LoyaltyTransactionResponse] = []


class LoyaltyRedeemRequest(BaseModel):
    points: int = Field(gt=0)
    note: str | None = None


class LoyaltyBonusRequest(BaseModel):
    user_id: int
    points: int = Field(gt=0, le=10000)
    description: str = Field(default="Bono promocional de fidelización", max_length=255)

