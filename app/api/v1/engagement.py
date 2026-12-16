from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_role
from app.models.engagement import GiftCard, LoyaltyAccount, LoyaltyTransaction
from app.models.user import Role, User
from app.schemas.engagement import (
    CouponCreate,
    CouponResponse,
    CouponUpdate,
    CouponValidateRequest,
    CouponValidationResponse,
    GiftCardCreate,
    GiftCardRedeemRequest,
    GiftCardResponse,
    GiftCardValidateRequest,
    GiftCardValidationResponse,
    LoyaltyAccountResponse,
    LoyaltyBonusRequest,
    LoyaltyRedeemRequest,
    WishlistAddRequest,
    WishlistAlertUpdate,
    WishlistItemResponse,
)
from app.services import engagement_service

router = APIRouter(tags=["engagement"])
admin_staff = Depends(require_role(Role.ADMINISTRADOR, Role.ENCARGADO, Role.SUPERADMIN))


# ==============================================================================
# CU-23: TARJETAS DE REGALO (GIFT CARDS)
# ==============================================================================

@router.get("/gift-cards", response_model=list[GiftCardResponse])
def list_gift_cards(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.list_gift_cards(db, user)


@router.post("/gift-cards", response_model=GiftCardResponse, status_code=status.HTTP_201_CREATED)
def create_gift_card(
    data: GiftCardCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.create_gift_card(db, user, data)


@router.post("/gift-cards/validate", response_model=GiftCardValidationResponse)
def validate_gift_card(
    data: GiftCardValidateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.validate_gift_card(db, user, data.code, data.subtotal)


@router.post("/gift-cards/redeem", response_model=GiftCardResponse)
def redeem_gift_card(
    data: GiftCardRedeemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.redeem_gift_card(db, user, data.code, data.amount, note=data.note)


@router.patch("/gift-cards/{card_id}/status", response_model=GiftCardResponse, dependencies=[admin_staff])
def update_gift_card_status(
    card_id: int,
    new_status: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    card = db.get(GiftCard, card_id)
    if not card:
        raise HTTPException(404, "Tarjeta de regalo no encontrada")
    if user.tenant_id is not None and card.tenant_id != user.tenant_id:
        raise HTTPException(403, "La tarjeta pertenece a otra empresa")
    card.status = new_status.upper()
    db.commit()
    db.refresh(card)
    return card


# ==============================================================================
# CU-24: WISHLIST + ALERTA DE REPOSICIÓN DE STOCK
# ==============================================================================

@router.get("/wishlist", response_model=list[WishlistItemResponse])
def get_wishlist(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.list_wishlist(db, user)


@router.post("/wishlist", response_model=WishlistItemResponse, status_code=status.HTTP_201_CREATED)
def add_to_wishlist(
    data: WishlistAddRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.upsert_wishlist_item(
        db, user, data.product_id, data.variant_id, data.notify_on_restock
    )


@router.patch("/wishlist/{product_id}/alert", response_model=WishlistItemResponse)
def toggle_wishlist_alert(
    product_id: int,
    data: WishlistAlertUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.upsert_wishlist_item(
        db, user, product_id, data.variant_id, data.notify_on_restock
    )


@router.delete("/wishlist/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_from_wishlist(
    product_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    engagement_service.remove_wishlist_item(db, user, product_id)


# ==============================================================================
# CU-25: CUPONES DE DESCUENTO + TARJETA DE PUNTOS (FIDELIZACIÓN)
# ==============================================================================

@router.get("/coupons", response_model=list[CouponResponse])
def list_coupons(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.list_coupons(db, user)


@router.post("/coupons", response_model=CouponResponse, status_code=status.HTTP_201_CREATED, dependencies=[admin_staff])
def create_coupon(
    data: CouponCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.create_coupon(db, user, data)


@router.patch("/coupons/{coupon_id}", response_model=CouponResponse, dependencies=[admin_staff])
def update_coupon(
    coupon_id: int,
    data: CouponUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.update_coupon(db, user, coupon_id, data)


@router.delete("/coupons/{coupon_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[admin_staff])
def delete_coupon(
    coupon_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    engagement_service.delete_coupon(db, user, coupon_id)


@router.post("/coupons/validate", response_model=CouponValidationResponse)
def validate_coupon(
    data: CouponValidateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return engagement_service.validate_coupon(db, user, data.code, data.subtotal)


@router.get("/loyalty/me", response_model=LoyaltyAccountResponse)
def get_my_loyalty(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = engagement_service.get_or_create_loyalty_account(db, user.id, user.tenant_id)
    db.commit()
    db.refresh(account)
    return engagement_service.loyalty_response(db, account)


@router.get("/loyalty/accounts", response_model=list[LoyaltyAccountResponse], dependencies=[admin_staff])
def list_loyalty_accounts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = select(LoyaltyAccount).order_by(LoyaltyAccount.lifetime_points.desc())
    if user.tenant_id is not None:
        q = q.where(LoyaltyAccount.tenant_id == user.tenant_id)
    accounts = db.scalars(q).all()
    return [engagement_service.loyalty_response(db, acc) for acc in accounts]


@router.post("/loyalty/redeem", response_model=LoyaltyAccountResponse)
def redeem_loyalty(
    data: LoyaltyRedeemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account, _ = engagement_service.redeem_loyalty_points(db, user, data.points, note=data.note)
    return engagement_service.loyalty_response(db, account)


@router.post("/loyalty/bonus", response_model=LoyaltyAccountResponse, dependencies=[admin_staff])
def grant_loyalty_bonus(
    data: LoyaltyBonusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = db.get(User, data.user_id)
    if not target:
        raise HTTPException(404, "Usuario no encontrado")
    if user.tenant_id is not None and target.tenant_id != user.tenant_id:
        raise HTTPException(403, "El cliente pertenece a otra empresa")
    account = engagement_service.get_or_create_loyalty_account(db, target.id, target.tenant_id)
    account.points_balance += data.points
    account.lifetime_points += data.points
    db.add(
        LoyaltyTransaction(
            account_id=account.id,
            points=data.points,
            tx_type="BONO",
            description=data.description,
        )
    )
    db.commit()
    db.refresh(account)
    return engagement_service.loyalty_response(db, account)

