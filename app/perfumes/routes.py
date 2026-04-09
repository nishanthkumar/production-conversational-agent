"""Perfume catalogue API."""

from flask import Blueprint, jsonify, request
from ..models import db, Perfume

perfumes_bp = Blueprint("perfumes", __name__)


@perfumes_bp.route("/search")
def search():
    q = request.args.get("q", "").strip()
    brand = request.args.get("brand", "").strip()
    gender = request.args.get("gender", "").strip()
    note = request.args.get("note", "").strip()
    limit = min(int(request.args.get("limit", 20)), 50)

    query = Perfume.query
    if q:
        query = query.filter(
            db.or_(
                Perfume.brand.ilike(f"%{q}%"),
                Perfume.range_name.ilike(f"%{q}%"),
                Perfume.product.ilike(f"%{q}%"),
            )
        )
    if brand:
        query = query.filter(Perfume.brand.ilike(f"%{brand}%"))
    if gender:
        query = query.filter(Perfume.gender.ilike(f"%{gender}%"))
    if note:
        query = query.filter(
            db.or_(
                Perfume.top_notes.ilike(f"%{note}%"),
                Perfume.mid_notes.ilike(f"%{note}%"),
                Perfume.base_notes.ilike(f"%{note}%"),
            )
        )
    perfumes = query.limit(limit).all()
    return jsonify([_serialize(p) for p in perfumes])


@perfumes_bp.route("/brands")
def brands():
    rows = db.session.query(Perfume.brand).distinct().order_by(Perfume.brand).all()
    return jsonify([r[0] for r in rows])


def _serialize(p):
    return {
        "sku": p.sku,
        "brand": p.brand,
        "range": p.range_name,
        "product": p.product,
        "top_notes": p.top_notes,
        "mid_notes": p.mid_notes,
        "base_notes": p.base_notes,
        "description": p.description,
        "image_url": p.image_url,
        "price": p.price,
        "tps_url": p.tps_url,
        "gender": p.gender,
        "rating": p.rating,
        "accords": p.accords,
    }
