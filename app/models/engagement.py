from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class GiftCard(Base):
    """CU-23: Tarjeta de regalo digital con saldo recargable/descontable por tenant."""
    __tablename__ = "tarjeta_regalo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(
        "id_empresa", ForeignKey("empresa.id", ondelete="CASCADE"), nullable=True, index=True
    )
    code: Mapped[str] = mapped_column("codigo", String(32), unique=True, nullable=False, index=True)
    initial_balance: Mapped[Decimal] = mapped_column("saldo_inicial", Numeric(12, 2), nullable=False)
    current_balance: Mapped[Decimal] = mapped_column("saldo_actual", Numeric(12, 2), nullable=False)
    purchaser_id: Mapped[int | None] = mapped_column(
        "id_comprador", ForeignKey("usuario.id", ondelete="SET NULL"), nullable=True
    )
    recipient_name: Mapped[str | None] = mapped_column("destinatario_nombre", String(120), nullable=True)
    recipient_email: Mapped[str | None] = mapped_column(
        "destinatario_email", String(180), nullable=True, index=True
    )
    message: Mapped[str | None] = mapped_column("mensaje", Text, nullable=True)
    design_theme: Mapped[str] = mapped_column("diseno", String(30), nullable=False, default="elegante")
    status: Mapped[str] = mapped_column("estado", String(20), nullable=False, default="ACTIVA", index=True)
    expires_at: Mapped[date | None] = mapped_column("fecha_expiracion", Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "fecha_creacion", DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    transactions: Mapped[list["GiftCardTransaction"]] = relationship(
        back_populates="gift_card", cascade="all, delete-orphan", order_by="GiftCardTransaction.created_at.desc()"
    )


class GiftCardTransaction(Base):
    __tablename__ = "movimiento_tarjeta_regalo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    gift_card_id: Mapped[int] = mapped_column(
        "id_tarjeta_regalo", ForeignKey("tarjeta_regalo.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int | None] = mapped_column(
        "id_usuario", ForeignKey("usuario.id", ondelete="SET NULL"), nullable=True
    )
    sale_id: Mapped[int | None] = mapped_column(
        "id_venta", ForeignKey("venta.id", ondelete="SET NULL"), nullable=True
    )
    amount: Mapped[Decimal] = mapped_column("monto", Numeric(12, 2), nullable=False)
    tx_type: Mapped[str] = mapped_column("tipo", String(20), nullable=False, default="CANJE")
    note: Mapped[str | None] = mapped_column("nota", String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "fecha", DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    gift_card: Mapped["GiftCard"] = relationship(back_populates="transactions")


class WishlistItem(Base):
    """CU-24: Lista de deseos (favoritos) y alerta automática de reposición de stock."""
    __tablename__ = "lista_deseos"
    __table_args__ = (
        UniqueConstraint("id_usuario", "id_producto", name="uq_wishlist_user_product"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(
        "id_empresa", ForeignKey("empresa.id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id: Mapped[int] = mapped_column(
        "id_usuario", ForeignKey("usuario.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        "id_producto", ForeignKey("producto.id", ondelete="CASCADE"), nullable=False, index=True
    )
    variant_id: Mapped[int | None] = mapped_column(
        "id_variante", ForeignKey("producto_variante.id", ondelete="SET NULL"), nullable=True, index=True
    )
    notify_on_restock: Mapped[bool] = mapped_column("notificar_reposicion", Boolean, default=False, nullable=False)
    notified_at: Mapped[datetime | None] = mapped_column("fecha_notificacion", DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "fecha_creacion", DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Coupon(Base):
    """CU-25: Cupones promocionales con código, vigencia y límite de usos por tenant."""
    __tablename__ = "cupon"
    __table_args__ = (
        UniqueConstraint("id_empresa", "codigo", name="uq_coupon_tenant_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(
        "id_empresa", ForeignKey("empresa.id", ondelete="CASCADE"), nullable=True, index=True
    )
    code: Mapped[str] = mapped_column("codigo", String(40), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column("descripcion", String(255), nullable=True)
    discount_type: Mapped[str] = mapped_column("tipo_descuento", String(20), nullable=False, default="percentage")
    discount_value: Mapped[Decimal] = mapped_column("valor_descuento", Numeric(12, 2), nullable=False)
    min_purchase: Mapped[Decimal] = mapped_column("compra_minima", Numeric(12, 2), nullable=False, default=Decimal("0"))
    max_uses: Mapped[int] = mapped_column("usos_maximos", Integer, nullable=False, default=100)
    current_uses: Mapped[int] = mapped_column("usos_actuales", Integer, nullable=False, default=0)
    expires_at: Mapped[date | None] = mapped_column("fecha_expiracion", Date, nullable=True)
    is_active: Mapped[bool] = mapped_column("activo", Boolean, default=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        "fecha_creacion", DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class LoyaltyAccount(Base):
    """CU-25: Cuenta de puntos de fidelización por cliente y empresa."""
    __tablename__ = "cuenta_fidelidad"
    __table_args__ = (
        UniqueConstraint("id_empresa", "id_usuario", name="uq_loyalty_tenant_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(
        "id_empresa", ForeignKey("empresa.id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id: Mapped[int] = mapped_column(
        "id_usuario", ForeignKey("usuario.id", ondelete="CASCADE"), nullable=False, index=True
    )
    points_balance: Mapped[int] = mapped_column("puntos_disponibles", Integer, nullable=False, default=0)
    lifetime_points: Mapped[int] = mapped_column("puntos_historicos", Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        "fecha_actualizacion", DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    transactions: Mapped[list["LoyaltyTransaction"]] = relationship(
        back_populates="account", cascade="all, delete-orphan", order_by="LoyaltyTransaction.created_at.desc()"
    )


class LoyaltyTransaction(Base):
    __tablename__ = "movimiento_fidelidad"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(
        "id_cuenta_fidelidad", ForeignKey("cuenta_fidelidad.id", ondelete="CASCADE"), nullable=False, index=True
    )
    points: Mapped[int] = mapped_column("puntos", Integer, nullable=False)
    tx_type: Mapped[str] = mapped_column("tipo", String(25), nullable=False, default="COMPRA")
    description: Mapped[str] = mapped_column("descripcion", String(255), nullable=False)
    sale_id: Mapped[int | None] = mapped_column(
        "id_venta", ForeignKey("venta.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        "fecha", DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    account: Mapped["LoyaltyAccount"] = relationship(back_populates="transactions")
