import secrets
import string
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.engagement import (
    Coupon,
    GiftCard,
    GiftCardTransaction,
    LoyaltyAccount,
    LoyaltyTransaction,
    WishlistItem,
)
from app.models.inventory import Stock
from app.models.notification import Notification
from app.models.product import Product, ProductVariant
from app.models.user import Role, User
from app.schemas.engagement import (
    CouponCreate,
    CouponUpdate,
    CouponValidationResponse,
    GiftCardCreate,
    GiftCardValidationResponse,
    LoyaltyAccountResponse,
    LoyaltyTransactionResponse,
    WishlistItemResponse,
)

POINTS_PER_TEN_BS = 1       # 1 punto por cada Bs. 10 comprados
POINTS_TO_BS_RATE = Decimal("0.10")  # 10 puntos = Bs. 1.00 de descuento


def _generate_gift_code(db: Session) -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(10):
        part1 = "".join(secrets.choice(alphabet) for _ in range(4))
        part2 = "".join(secrets.choice(alphabet) for _ in range(4))
        code = f"GIFT-{part1}-{part2}"
        if not db.scalar(select(GiftCard).where(GiftCard.code == code)):
            return code
    raise HTTPException(500, "No se pudo generar un código único para la tarjeta de regalo")


def _compute_tier(lifetime_points: int) -> tuple[str, str | None, int, int]:
    if lifetime_points >= 600:
        return ("Oro", None, 0, 100)
    if lifetime_points >= 200:
        remaining = 600 - lifetime_points
        pct = min(100, int(((lifetime_points - 200) / 400) * 100))
        return ("Plata", "Oro", remaining, pct)
    remaining = 200 - lifetime_points
    pct = min(100, int((lifetime_points / 200) * 100))
    return ("Bronce", "Plata", remaining, pct)


# ==============================================================================
# CU-23: TARJETAS DE REGALO DIGITALES (GIFT CARDS)
# ==============================================================================

def list_gift_cards(db: Session, user: User, tenant_id: int | None = None) -> list[GiftCard]:
    eff_tenant = user.tenant_id if user.role != Role.SUPERADMIN else (tenant_id or user.tenant_id)
    query = select(GiftCard).order_by(GiftCard.created_at.desc())
    if eff_tenant is not None:
        query = query.where(GiftCard.tenant_id == eff_tenant)
    if user.role == Role.CLIENTE:
        email = (user.email or "").lower().strip()
        query = query.where(
            or_(
                GiftCard.purchaser_id == user.id,
                func.lower(GiftCard.recipient_email) == email,
            )
        )
    return list(db.scalars(query).all())


def create_gift_card(db: Session, user: User, data: GiftCardCreate) -> GiftCard:
    tenant_id = user.tenant_id
    code = data.code.upper().strip() if data.code else _generate_gift_code(db)
    if db.scalar(select(GiftCard).where(GiftCard.code == code)):
        raise HTTPException(409, f"El código de tarjeta de regalo '{code}' ya existe")

    expires_at = data.expires_at or (date.today() + timedelta(days=365))
    recipient_email = data.recipient_email.strip().lower() if data.recipient_email else (
        user.email.lower() if user.role == Role.CLIENTE else None
    )
    recipient_name = data.recipient_name or (user.full_name if user.role == Role.CLIENTE else "Portador")

    card = GiftCard(
        tenant_id=tenant_id,
        code=code,
        initial_balance=data.initial_balance,
        current_balance=data.initial_balance,
        purchaser_id=user.id,
        recipient_name=recipient_name,
        recipient_email=recipient_email,
        message=data.message or "¡Disfruta tu tarjeta de regalo en nuestra tienda!",
        design_theme=data.design_theme or "elegante",
        status="ACTIVA",
        expires_at=expires_at,
    )
    db.add(card)
    db.flush()
    db.add(
        GiftCardTransaction(
            gift_card_id=card.id,
            user_id=user.id,
            amount=data.initial_balance,
            tx_type="EMISION",
            note=f"Emisión inicial por {user.full_name or user.email}",
        )
    )

    # Si el destinatario existe como usuario, le notificamos
    if recipient_email:
        recipient_user = db.scalar(select(User).where(func.lower(User.email) == recipient_email))
        if recipient_user and recipient_user.id != user.id:
            db.add(
                Notification(
                    tenant_id=tenant_id,
                    user_id=recipient_user.id,
                    title="🎁 ¡Recibiste una Tarjeta de Regalo!",
                    message=f"Tienes una Gift Card por Bs. {data.initial_balance:.2f} con el código {code}.",
                    type="promotion",
                    link="/gift-cards",
                )
            )

    db.commit()
    db.refresh(card)
    return card


def validate_gift_card(
    db: Session, user: User, code: str, subtotal: Decimal = Decimal("0")
) -> GiftCardValidationResponse:
    clean_code = code.upper().strip()
    card = db.scalar(select(GiftCard).where(GiftCard.code == clean_code))
    if not card:
        raise HTTPException(404, "Tarjeta de regalo no encontrada")
    if user.tenant_id is not None and card.tenant_id is not None and card.tenant_id != user.tenant_id:
        raise HTTPException(403, "Esta tarjeta de regalo pertenece a otra tienda")
    if card.status != "ACTIVA":
        raise HTTPException(400, f"La tarjeta de regalo está en estado '{card.status}'")
    if card.expires_at and card.expires_at < date.today():
        card.status = "EXPIRADA"
        db.commit()
        raise HTTPException(400, "La tarjeta de regalo ha expirado")
    if card.current_balance <= 0:
        raise HTTPException(400, "La tarjeta de regalo no tiene saldo disponible")

    applicable = min(card.current_balance, subtotal) if subtotal > 0 else card.current_balance
    remaining = card.current_balance - applicable
    return GiftCardValidationResponse(
        valid=True,
        code=card.code,
        current_balance=card.current_balance,
        applicable_amount=applicable,
        remaining_after_use=remaining,
        message=f"Tarjeta válida. Saldo disponible: Bs. {card.current_balance:.2f}",
    )


def redeem_gift_card(
    db: Session,
    user: User,
    code: str,
    amount: Decimal,
    sale_id: int | None = None,
    note: str | None = None,
    commit: bool = True,
) -> GiftCard:
    clean_code = code.upper().strip()
    card = db.scalar(select(GiftCard).where(GiftCard.code == clean_code).with_for_update())
    if not card:
        raise HTTPException(404, "Tarjeta de regalo no encontrada")
    if user.tenant_id is not None and card.tenant_id is not None and card.tenant_id != user.tenant_id:
        raise HTTPException(403, "Esta tarjeta de regalo pertenece a otra tienda")
    if card.status != "ACTIVA":
        raise HTTPException(400, f"La tarjeta de regalo está '{card.status}'")
    if card.expires_at and card.expires_at < date.today():
        card.status = "EXPIRADA"
        if commit:
            db.commit()
        raise HTTPException(400, "La tarjeta de regalo ha expirado")
    if amount <= 0:
        raise HTTPException(400, "El monto a canjear debe ser mayor a cero")

    deducted = min(card.current_balance, amount)
    if deducted <= 0:
        raise HTTPException(400, "Saldo insuficiente en la tarjeta de regalo")

    card.current_balance = (card.current_balance - deducted).quantize(Decimal("0.01"))
    if card.current_balance <= 0:
        card.status = "AGOTADA"

    db.add(
        GiftCardTransaction(
            gift_card_id=card.id,
            user_id=user.id,
            sale_id=sale_id,
            amount=-deducted,
            tx_type="CANJE",
            note=note or (f"Canje en venta #{sale_id}" if sale_id else "Canje manual de tarjeta"),
        )
    )
    if commit:
        db.commit()
        db.refresh(card)
    return card


# ==============================================================================
# CU-24: LISTA DE DESEOS (WISHLIST) + ALERTA DE REPOSICIÓN DE STOCK
# ==============================================================================

def _product_available_stock(db: Session, product_id: int, tenant_id: int | None) -> int:
    q = (
        select(func.coalesce(func.sum(Stock.physical_stock - Stock.reserved_stock), 0))
        .join(ProductVariant, ProductVariant.id == Stock.variant_id)
        .join(Branch, Branch.id == Stock.branch_id)
        .where(ProductVariant.product_id == product_id)
    )
    if tenant_id is not None:
        q = q.where(Branch.tenant_id == tenant_id)
    val = db.scalar(q) or 0
    return max(0, int(val))


def list_wishlist(db: Session, user: User) -> list[WishlistItemResponse]:
    items = db.scalars(
        select(WishlistItem)
        .where(WishlistItem.user_id == user.id)
        .order_by(WishlistItem.created_at.desc())
    ).all()
    results: list[WishlistItemResponse] = []
    for item in items:
        product = db.get(Product, item.product_id)
        if not product:
            continue
        if user.tenant_id is not None and product.tenant_id is not None and product.tenant_id != user.tenant_id:
            continue
        avail = _product_available_stock(db, product.id, user.tenant_id or product.tenant_id)
        results.append(
            WishlistItemResponse(
                id=item.id,
                product_id=product.id,
                variant_id=item.variant_id,
                product_name=product.name,
                brand=product.brand,
                price=product.base_price,
                image_url=product.image_url,
                available_stock=avail,
                in_stock=avail > 0,
                notify_on_restock=item.notify_on_restock,
                notified_at=item.notified_at,
                created_at=item.created_at,
            )
        )
    return results


def upsert_wishlist_item(
    db: Session, user: User, product_id: int, variant_id: int | None, notify_on_restock: bool
) -> WishlistItemResponse:
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Producto no encontrado")
    if user.tenant_id is not None and product.tenant_id is not None and product.tenant_id != user.tenant_id:
        raise HTTPException(403, "El producto pertenece a otra tienda")

    existing = db.scalar(
        select(WishlistItem).where(
            WishlistItem.user_id == user.id,
            WishlistItem.product_id == product_id,
        )
    )
    if existing:
        existing.variant_id = variant_id or existing.variant_id
        existing.notify_on_restock = notify_on_restock
        if notify_on_restock:
            existing.notified_at = None
        item = existing
    else:
        item = WishlistItem(
            tenant_id=user.tenant_id or product.tenant_id,
            user_id=user.id,
            product_id=product_id,
            variant_id=variant_id,
            notify_on_restock=notify_on_restock,
        )
        db.add(item)
    db.commit()
    db.refresh(item)
    avail = _product_available_stock(db, product.id, user.tenant_id or product.tenant_id)
    return WishlistItemResponse(
        id=item.id,
        product_id=product.id,
        variant_id=item.variant_id,
        product_name=product.name,
        brand=product.brand,
        price=product.base_price,
        image_url=product.image_url,
        available_stock=avail,
        in_stock=avail > 0,
        notify_on_restock=item.notify_on_restock,
        notified_at=item.notified_at,
        created_at=item.created_at,
    )


def remove_wishlist_item(db: Session, user: User, product_id: int) -> None:
    existing = db.scalar(
        select(WishlistItem).where(
            WishlistItem.user_id == user.id,
            WishlistItem.product_id == product_id,
        )
    )
    if existing:
        db.delete(existing)
        db.commit()


def trigger_restock_alerts(db: Session, variant_id: int, branch_id: int) -> int:
    """
    Hook automático llamado al reponer inventario (CU-24).
    Notifica a todos los clientes con alerta activa en su Wishlist para este producto/variante.
    """
    variant = db.get(ProductVariant, variant_id)
    if not variant:
        return 0
    product = db.get(Product, variant.product_id)
    branch = db.get(Branch, branch_id)
    if not product:
        return 0

    waiting_items = db.scalars(
        select(WishlistItem).where(
            WishlistItem.product_id == product.id,
            WishlistItem.notify_on_restock == True,
            WishlistItem.notified_at.is_(None),
        )
    ).all()

    notified = 0
    now = datetime.now(timezone.utc)
    branch_name = branch.name if branch else "tu sucursal"
    for item in waiting_items:
        if item.variant_id is not None and item.variant_id != variant_id:
            continue
        db.add(
            Notification(
                tenant_id=item.tenant_id or product.tenant_id,
                user_id=item.user_id,
                title="🔔 ¡Ya volvió el stock de tu favorito!",
                message=f"La prenda '{product.name}' ya tiene nuevas unidades disponibles en {branch_name}.",
                type="system",
                link=f"/catalog/{product.id}",
            )
        )
        item.notified_at = now
        notified += 1

    return notified


# ==============================================================================
# CU-25: CUPONES DE DESCUENTO + TARJETA DE PUNTOS (FIDELIZACIÓN)
# ==============================================================================

def list_coupons(db: Session, user: User) -> list[Coupon]:
    query = select(Coupon).order_by(Coupon.created_at.desc())
    if user.tenant_id is not None:
        query = query.where(Coupon.tenant_id == user.tenant_id)
    if user.role == Role.CLIENTE:
        query = query.where(Coupon.is_active == True)
    return list(db.scalars(query).all())


def create_coupon(db: Session, user: User, data: CouponCreate) -> Coupon:
    code = data.code.upper().strip()
    existing = db.scalar(
        select(Coupon).where(Coupon.tenant_id == user.tenant_id, Coupon.code == code)
    )
    if existing:
        raise HTTPException(409, f"Ya existe un cupón con el código '{code}' en esta empresa")
    if data.discount_type == "percentage" and data.discount_value > 100:
        raise HTTPException(400, "El porcentaje de descuento no puede superar el 100%")

    coupon = Coupon(
        tenant_id=user.tenant_id,
        code=code,
        description=data.description,
        discount_type=data.discount_type,
        discount_value=data.discount_value,
        min_purchase=data.min_purchase,
        max_uses=data.max_uses,
        expires_at=data.expires_at,
        is_active=data.is_active,
    )
    db.add(coupon)
    db.commit()
    db.refresh(coupon)
    return coupon


def update_coupon(db: Session, user: User, coupon_id: int, data: CouponUpdate) -> Coupon:
    coupon = db.get(Coupon, coupon_id)
    if not coupon:
        raise HTTPException(404, "Cupón no encontrado")
    if user.tenant_id is not None and coupon.tenant_id != user.tenant_id:
        raise HTTPException(403, "El cupón pertenece a otra empresa")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(coupon, k, v)
    db.commit()
    db.refresh(coupon)
    return coupon


def delete_coupon(db: Session, user: User, coupon_id: int) -> None:
    coupon = db.get(Coupon, coupon_id)
    if not coupon:
        raise HTTPException(404, "Cupón no encontrado")
    if user.tenant_id is not None and coupon.tenant_id != user.tenant_id:
        raise HTTPException(403, "El cupón pertenece a otra empresa")
    db.delete(coupon)
    db.commit()


def validate_coupon(db: Session, user: User, code: str, subtotal: Decimal) -> CouponValidationResponse:
    clean_code = code.upper().strip()
    query = select(Coupon).where(Coupon.code == clean_code)
    if user.tenant_id is not None:
        query = query.where(Coupon.tenant_id == user.tenant_id)
    coupon = db.scalar(query)
    if not coupon:
        raise HTTPException(404, f"El cupón '{clean_code}' no existe en esta tienda")
    if not coupon.is_active:
        raise HTTPException(400, "Este cupón se encuentra desactivado")
    if coupon.expires_at and coupon.expires_at < date.today():
        raise HTTPException(400, "Este cupón ha expirado")
    if coupon.current_uses >= coupon.max_uses:
        raise HTTPException(400, "Este cupón ya alcanzó el límite máximo de usos")
    if subtotal < coupon.min_purchase:
        raise HTTPException(
            400, f"Compra mínima requerida para este cupón: Bs. {coupon.min_purchase:.2f}"
        )

    if coupon.discount_type == "percentage":
        discount = (subtotal * coupon.discount_value / Decimal("100")).quantize(Decimal("0.01"))
    else:
        discount = min(subtotal, coupon.discount_value).quantize(Decimal("0.01"))
    final_total = max(Decimal("0.00"), (subtotal - discount).quantize(Decimal("0.01")))
    return CouponValidationResponse(
        valid=True,
        code=coupon.code,
        discount_type=coupon.discount_type,
        discount_value=coupon.discount_value,
        discount_amount=discount,
        final_total=final_total,
        message=f"Cupón '{coupon.code}' aplicado: -Bs. {discount:.2f}",
    )


def get_or_create_loyalty_account(db: Session, user_id: int, tenant_id: int | None) -> LoyaltyAccount:
    account = db.scalar(
        select(LoyaltyAccount).where(
            LoyaltyAccount.user_id == user_id,
            LoyaltyAccount.tenant_id == tenant_id,
        )
    )
    if not account:
        account = LoyaltyAccount(
            user_id=user_id,
            tenant_id=tenant_id,
            points_balance=0,
            lifetime_points=0,
        )
        db.add(account)
        db.flush()
    return account


def loyalty_response(db: Session, account: LoyaltyAccount) -> LoyaltyAccountResponse:
    user = db.get(User, account.user_id)
    tier, next_tier, to_next, progress = _compute_tier(account.lifetime_points)
    bs_value = (Decimal(account.points_balance) * POINTS_TO_BS_RATE).quantize(Decimal("0.01"))
    return LoyaltyAccountResponse(
        user_id=account.user_id,
        user_name=user.full_name if user else None,
        tenant_id=account.tenant_id,
        points_balance=account.points_balance,
        lifetime_points=account.lifetime_points,
        tier=tier,
        next_tier=next_tier,
        points_to_next_tier=to_next,
        progress_percent=progress,
        bs_value=bs_value,
        transactions=[LoyaltyTransactionResponse.model_validate(t) for t in account.transactions[:20]],
    )


def award_points_for_sale(
    db: Session, user_id: int, tenant_id: int | None, sale_id: int, total: Decimal
) -> int:
    earned = int(total // Decimal("10")) * POINTS_PER_TEN_BS
    if earned <= 0:
        return 0
    account = get_or_create_loyalty_account(db, user_id, tenant_id)
    account.points_balance += earned
    account.lifetime_points += earned
    db.add(
        LoyaltyTransaction(
            account_id=account.id,
            points=earned,
            tx_type="COMPRA",
            description=f"Puntos ganados por compra #{sale_id} (Bs. {total:.2f})",
            sale_id=sale_id,
        )
    )
    return earned


def redeem_loyalty_points(
    db: Session,
    user: User,
    points: int,
    sale_id: int | None = None,
    note: str | None = None,
    commit: bool = True,
) -> tuple[LoyaltyAccount, Decimal]:
    account = get_or_create_loyalty_account(db, user.id, user.tenant_id)
    if points <= 0 or points > account.points_balance:
        raise HTTPException(
            400, f"Puntos insuficientes. Disponibles: {account.points_balance} pts"
        )
    bs_discount = (Decimal(points) * POINTS_TO_BS_RATE).quantize(Decimal("0.01"))
    account.points_balance -= points
    db.add(
        LoyaltyTransaction(
            account_id=account.id,
            points=-points,
            tx_type="CANJE",
            description=note or f"Canje de {points} puntos por Bs. {bs_discount:.2f}",
            sale_id=sale_id,
        )
    )
    if commit:
        db.commit()
        db.refresh(account)
    return account, bs_discount

