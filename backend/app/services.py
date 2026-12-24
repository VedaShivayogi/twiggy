"""Business rules and guardrails. REST and MCP must both go through here."""
import hashlib, secrets, time
from sqlalchemy import select, update
from .db import Confirmation, Dish, Order, Restaurant, Session, User

TRAVEL_MIN_PER_KM = 3
CONFIRM_TTL = 300
HIGH_VALUE = 2000
STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
STAGE_SECONDS = 30  # simulator speed

class Rejected(ValueError):
    pass

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def create_user(diet, allergens, city, budget):
    token = secrets.token_urlsafe(32)
    with Session.begin() as s:
        s.add(User(token_hash=digest(token), diet=diet, city=city, budget=budget,
                   allergens=[norm(a) for a in allergens], cart={}))
    return token

def user_id(token):
    with Session() as s:
        return s.scalar(select(User.id).where(User.token_hash == digest(token)))

def norm(a):
    return a.strip().lower().removesuffix("s")

def check(user, dish):
    """Fail closed: missing metadata is treated as unsafe."""
    if user.allergens:
        if dish.allergens is None:
            raise Rejected("Allergen information is missing for this dish")
        hit = set(user.allergens) & {norm(a) for a in dish.allergens}
        if hit:
            raise Rejected(f"Contains your allergen: {', '.join(sorted(hit))}")
    if user.diet == "veg" and dish.is_veg is not True:
        raise Rejected("Dish is not confirmed vegetarian")
    if user.diet == "jain" and dish.is_jain is not True:
        raise Rejected("Dish is not confirmed Jain")

def eta(r):
    return r.prep_minutes + round(r.distance_km * TRAVEL_MIN_PER_KM)

def search_restaurants(uid, cuisine=None, min_rating=0.0, max_eta=None,
                       max_price=None, veg_only=False):
    with Session() as s:
        u = s.get(User, uid)
        rows = s.scalars(select(Restaurant).where(
            Restaurant.city.ilike(u.city), Restaurant.is_open,
            Restaurant.rating >= min_rating)).all()
        out = []
        for r in rows:
            if cuisine and cuisine.lower() not in r.cuisine.lower():
                continue
            if max_eta and eta(r) > max_eta:
                continue
            if (max_price or veg_only) and not get_menu(uid, r.id, max_price, veg_only):
                continue
            out.append(dict(id=r.id, name=r.name, cuisine=r.cuisine,
                            rating=r.rating, eta_minutes=eta(r)))
        return sorted(out, key=lambda x: -x["rating"])[:20]

def get_menu(uid, restaurant_id, max_price=None, veg_only=False):
    with Session() as s:
        u = s.get(User, uid)
        out = []
        for d in s.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id)):
            if (max_price and d.price > max_price) or (veg_only and d.is_veg is not True):
                continue
            try:
                check(u, d)
            except Rejected:
                continue
            out.append(dict(id=d.id, name=d.name, price=d.price))
        return out

def priced(s, user, cart):
    """Re-validate every item against current data and compute the total."""
    items, total, shops = [], 0, set()
    for dish_id, qty in cart.items():
        d = s.get(Dish, dish_id)
        if not d:
            raise Rejected("Dish no longer exists")
        check(user, d)
        r = s.get(Restaurant, d.restaurant_id)
        if not r.is_open:
            raise Rejected(f"{r.name} is closed")
        shops.add(r.id)
        items.append(dict(dish_id=d.id, name=d.name, qty=qty, price=d.price))
        total += d.price * qty
    if len(shops) > 1:
        raise Rejected("Cart can hold dishes from only one restaurant")
    return dict(items=items, total=round(total, 2))

def add_to_cart(uid, dish_id, quantity):
    """Sets the quantity of a dish; 0 removes it."""
    if not 0 <= quantity <= 20:
        raise Rejected("Quantity must be 0 to 20")
    with Session.begin() as s:
        u = s.get(User, uid)
        cart = dict(u.cart)
        cart.pop(dish_id, None)
        if quantity:
            cart[dish_id] = quantity
        result = priced(s, u, cart)
        u.cart = cart
        return result

def view_cart(uid):
    with Session() as s:
        u = s.get(User, uid)
        return priced(s, u, u.cart)

def preview_order(uid):
    with Session.begin() as s:
        u = s.get(User, uid)
        p = priced(s, u, u.cart)
        if not p["items"]:
            raise Rejected("Cart is empty")
        cid = secrets.token_urlsafe(24)
        s.add(Confirmation(id=cid, user_id=uid, cart=u.cart, total=p["total"],
                           expires=time.time() + CONFIRM_TTL))
        return dict(**p, confirmation_id=cid, over_budget=p["total"] > u.budget,
                    needs_extra_confirmation=p["total"] > HIGH_VALUE)

def place_order(uid, confirmation_id, confirm_high_value=False):
    with Session.begin() as s:
        u = s.get(User, uid)
        c = s.get(Confirmation, confirmation_id)
        if not c or c.user_id != uid or c.used or c.expires < time.time():
            raise Rejected("Invalid, used or expired confirmation ID")
        p = priced(s, u, u.cart)
        if u.cart != c.cart or p["total"] != c.total:
            raise Rejected("Cart or price changed; preview again")
        if c.total > HIGH_VALUE and not confirm_high_value:
            raise Rejected("Order above ₹2,000 needs extra confirmation")
        # atomic claim: only one concurrent request can flip used
        claimed = s.execute(update(Confirmation).where(
            Confirmation.id == c.id, Confirmation.used.is_(False)).values(used=True))
        if claimed.rowcount != 1:
            raise Rejected("Confirmation already used")
        o = Order(id=secrets.token_hex(8), user_id=uid, items=u.cart,
                  total=c.total, created=time.time())
        s.add(o)
        u.cart = {}
        return dict(order_id=o.id, status="PLACED", total=o.total)

def status(o):
    if o.cancelled:
        return "CANCELLED"
    return STAGES[min(int((time.time() - o.created) // STAGE_SECONDS), 4)]

def own_order(s, uid, order_id):
    o = s.get(Order, order_id)
    if not o or o.user_id != uid:
        raise Rejected("Order not found")
    return o

def track_order(uid, order_id):
    with Session() as s:
        o = own_order(s, uid, order_id)
        return dict(order_id=o.id, status=status(o), total=o.total)

def cancel_order(uid, order_id):
    with Session.begin() as s:
        o = own_order(s, uid, order_id)
        if status(o) not in ("PLACED", "ACCEPTED"):
            raise Rejected("Order can no longer be cancelled")
        o.cancelled = True
        return dict(order_id=o.id, status="CANCELLED", total=o.total)
