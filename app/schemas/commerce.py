import enum
from datetime import date as DateType, datetime, time
from decimal import Decimal
from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class CartStatus(str, enum.Enum):
    ACTIVO = "activo"
    COMPLETADO = "completado"
    ANULADO = "anulado"


class SaleType(str, enum.Enum):
    DIGITAL = "digital"
    POS = "pos"


class PaymentStatus(str, enum.Enum):
    PENDIENTE = "pendiente"
    COMPLETADO = "completado"
    FALLIDO = "fallido"
    REEMBOLSADO = "reembolsado"


class ReservationStatus(str, enum.Enum):
    PENDIENTE = "pendiente"
    CONFIRMADA = "confirmada"
    PREPARACION = "preparacion"
    LISTA = "lista"
    ASIGNADA = "asignada"
    EN_PROBADOR = "en_probador"
    CHECKOUT = "checkout"
    EN_TIENDA = "en_tienda"
    COMPLETADA = "completada"
    CANCELADA = "cancelada"
    REEMBOLSADA = "reembolsada"
    DEVUELTA = "devuelta"


class CartItemRequest(BaseModel):
    stock_id: int
    quantity: int = Field(gt=0)


class CartItemUpdate(BaseModel):
    quantity: int = Field(gt=0)


class CartItemResponse(BaseModel):
    id: int
    stock_id: int
    quantity: int
    price: Decimal
    is_wholesale_applied: bool = False
    wholesale_min_qty: int = 3
    variant_id: int
    product_id: int
    product_name: str
    size: str | None = None
    color: str | None = None


class CartResponse(BaseModel):
    id: int
    status: CartStatus
    items: list[CartItemResponse]
    total: Decimal


class CheckoutRequest(BaseModel):
    branch_id: int
    payment_provider: str = "stripe"
    payment_status: PaymentStatus = PaymentStatus.PENDIENTE
    payment_reference: str | None = None
    idempotency_key: str | None = None
    card_token: str | None = None
    simulate_rejection: bool = False
    tax_id: str | None = None
    business_name: str | None = None
    coupon_code: str | None = None
    gift_card_code: str | None = None
    redeem_points: int = Field(default=0, ge=0)


class QrPaymentRequest(BaseModel):
    amount: Decimal | None = None
    currency: str = "usd"
    description: str = "Pago FashionStore"


class QrPaymentResponse(BaseModel):
    reference: str
    qr_code_base64: str
    payment_url: str
    amount: Decimal
    currency: str


class SaleItemInput(BaseModel):
    stock_id: int
    quantity: int = Field(gt=0)


class PosSaleCreate(BaseModel):
    branch_id: int
    client_id: int
    items: list[SaleItemInput] = Field(min_length=1)
    paid: bool = True
    payment_provider: str = "stripe"
    payment_status: PaymentStatus | None = None
    payment_reference: str | None = None
    tax_id: str | None = None
    business_name: str | None = None
    coupon_code: str | None = None
    gift_card_code: str | None = None
    redeem_points: int = Field(default=0, ge=0)


class SaleItemResponse(ORMModel):
    id: int
    stock_id: int
    quantity: int
    unit_price: Decimal
    variant_id: int | None = None
    product_id: int | None = None
    product_name: str | None = None
    brand: str | None = None
    size: str | None = None
    color: str | None = None


class SalePaymentResponse(ORMModel):
    id: int
    sale_id: int
    amount: Decimal
    status: PaymentStatus
    paid_at: datetime | None
    reference: str | None


class SaleResponse(ORMModel):
    id: int
    client_id: int
    user_id: int | None
    branch_id: int
    sale_date: datetime
    total: Decimal
    sale_type: str = "pos"
    sync_status: str = "CONFIRMADO"
    offline_uuid: str | None = None
    delivery_status: str = "PAGADO"
    customer_notes: str | None = None
    tax_id: str | None = None
    business_name: str | None = None
    coupon_code: str | None = None
    gift_card_code: str | None = None
    redeem_points: int = Field(default=0, ge=0)
    delivered_at: datetime | None = None
    items: list[SaleItemResponse] = []
    payments: list[SalePaymentResponse] = []


class DeliveryStatusUpdate(BaseModel):
    delivery_status: str = Field(description="Estado de entrega: POR_DESPACHAR, ENVIADO, ENTREGADO_CONFORME")
    notes: str | None = Field(default=None, max_length=255)


class CustomerDeliveryConfirmation(BaseModel):
    notes: str | None = Field(default=None, max_length=255, description="Confirmación de conformidad del cliente al recibir la prenda")


class ReceiptResponse(BaseModel):
    sale_id: int
    receipt_number: str
    invoice_number: str
    sale_date: datetime
    sale_type: str = "pos"
    branch_id: int
    client_id: int
    tax_id: str | None = None
    business_name: str | None = None
    coupon_code: str | None = None
    gift_card_code: str | None = None
    redeem_points: int = Field(default=0, ge=0)
    subtotal: Decimal
    total: Decimal
    payment_status: PaymentStatus
    items: list[SaleItemResponse]


class InvoiceResponse(BaseModel):
    """Documento fiscal de una venta (proveedor `simulated` o uno real conectado después)."""
    provider: str
    invoice_number: str
    sale_id: int
    issued_at: datetime
    issuer_name: str
    issuer_tax_id: str | None
    customer_id: int
    customer_tax_id: str | None = None
    customer_business_name: str | None = None
    tax_rate: Decimal
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    payment_status: PaymentStatus
    payment_reference: str | None
    disclaimer: str


class ReservationItemInput(BaseModel):
    stock_id: int
    quantity: int = Field(gt=0)


class ReservationCreate(BaseModel):
    branch_id: int
    reservation_date: DateType
    reservation_time: time
    items: list[ReservationItemInput] = Field(min_length=1)


class ReservationUpdate(BaseModel):
    reservation_date: DateType | None = None
    reservation_time: time | None = None
    status: ReservationStatus | None = None
    fitting_room: int | None = Field(default=None, ge=1)


class ReservationItemResponse(ORMModel):
    id: int
    stock_id: int
    quantity: int


class ReservationResponse(ORMModel):
    id: int
    client_id: int
    branch_id: int
    reservation_date: DateType
    reservation_time: time
    status: ReservationStatus
    fitting_room: int | None = None
    prepared_at: datetime | None = None
    assigned_at: datetime | None = None
    checked_out_at: datetime | None = None
    refunded_at: datetime | None = None
    items: list[ReservationItemResponse] = []


class CashCloseRequest(BaseModel):
    branch_id: int
    initial_amount: Decimal = Decimal("0.00")
    cash_sales: Decimal = Decimal("0.00")
    card_sales: Decimal = Decimal("0.00")
    qr_sales: Decimal = Decimal("0.00")
    total_sales: Decimal = Decimal("0.00")
    sales_count: int = 0
    counted_amount: Decimal = Decimal("0.00")
    difference: Decimal = Decimal("0.00")
    status_text: str = "Cuadrado exacto (Sin diferencias)"


class CashCloseResponse(BaseModel):
    status: str
    message: str
    branch_id: int
    total_sales: Decimal
    closed_at: str