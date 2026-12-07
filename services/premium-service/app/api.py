from fastapi import APIRouter, Depends, HTTPException, Request
from insurance_common.app import request_id
from insurance_common.audit import audit
from insurance_common.auth import ADMIN, CUSTOMER, SERVICE, UNDERWRITER, Principal, require_roles
from insurance_common.timeutil import money, utcnow
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Calculation, PremiumRule, PremiumRuleHistory
from .pricing import PricingError, calculate
from .schemas import CalculationOut, CalculationRequest, PremiumRuleInput, PremiumRuleOut, ProductCode, ProductOut
from .seed import SEED_RULES

SERVICE_NAME = "premium-service"


def rule_out(product_code: str, version: int, document: dict, updated_by: str, updated_at) -> dict:
    return {
        "product_code": product_code,
        "version": version,
        **document,
        "updated_by": updated_by,
        "updated_at": updated_at,
    }


def seed_rules(db: Session) -> None:
    for code, document in SEED_RULES.items():
        if db.get(PremiumRule, code) is None:
            now = utcnow()
            db.add(PremiumRule(product_code=code, version=1, document=document, updated_by="system", updated_at=now))
            db.add(
                PremiumRuleHistory(product_code=code, version=1, document=document, updated_by="system", updated_at=now)
            )
    db.commit()


def build_router(database, bus) -> APIRouter:
    router = APIRouter(tags=["premium"])
    get_db = database.dependency

    def load_rule(db: Session, code: str) -> PremiumRule:
        rule = db.get(PremiumRule, code)
        if rule is None:
            raise HTTPException(404, f"No premium rule for product {code}")
        return rule

    @router.get("/premium/products", response_model=list[ProductOut])
    def products(db: Session = Depends(get_db)):
        rules = db.scalars(select(PremiumRule).order_by(PremiumRule.product_code)).all()
        return [
            ProductOut(
                product_code=r.product_code,
                name=r.document["name"],
                min_sum_insured=r.document["min_sum_insured"],
                max_sum_insured=r.document["max_sum_insured"],
                min_term_years=r.document["min_term_years"],
                max_term_years=r.document["max_term_years"],
                min_age=r.document["age_bands"][0]["min_age"],
                max_age=r.document["age_bands"][-1]["max_age"],
            )
            for r in rules
        ]

    @router.post("/premium/calculate", response_model=CalculationOut)
    def calculate_premium(
        body: CalculationRequest,
        p: Principal = Depends(require_roles(CUSTOMER, ADMIN, UNDERWRITER, SERVICE)),
        db: Session = Depends(get_db),
    ):
        rule = load_rule(db, body.product_code)
        try:
            breakdown = calculate(
                rule.document,
                sum_insured=body.sum_insured,
                term_years=body.term_years,
                age=body.age,
                smoker=body.smoker,
                occupation_class=body.occupation_class,
            )
        except PricingError as exc:
            raise HTTPException(422, f"{exc} (BR-Q2)") from exc
        inputs = {
            "sum_insured": str(money(body.sum_insured)),
            "term_years": body.term_years,
            "age": body.age,
            "smoker": body.smoker,
            "occupation_class": body.occupation_class,
        }
        calc = Calculation(
            product_code=body.product_code,
            rule_version=rule.version,
            inputs=inputs,
            breakdown=breakdown,
            total_premium=breakdown["total_premium"],
            requested_by=p.sub,
        )
        db.add(calc)
        db.commit()
        return CalculationOut(
            calculation_id=calc.id,
            product_code=body.product_code,
            rule_version=rule.version,
            breakdown=breakdown,
            total_premium=breakdown["total_premium"],
            calculated_at=calc.created_at,
            **inputs,
        )

    @router.get("/premium/rules", response_model=list[PremiumRuleOut])
    def list_rules(_p: Principal = Depends(require_roles(ADMIN, UNDERWRITER)), db: Session = Depends(get_db)):
        rules = db.scalars(select(PremiumRule).order_by(PremiumRule.product_code)).all()
        return [rule_out(r.product_code, r.version, r.document, r.updated_by, r.updated_at) for r in rules]

    @router.get("/premium/rules/{product_code}", response_model=PremiumRuleOut)
    def get_rule(
        product_code: ProductCode,
        _p: Principal = Depends(require_roles(ADMIN, UNDERWRITER)),
        db: Session = Depends(get_db),
    ):
        r = load_rule(db, product_code)
        return rule_out(r.product_code, r.version, r.document, r.updated_by, r.updated_at)

    @router.put("/premium/rules/{product_code}", response_model=PremiumRuleOut)
    def update_rule(
        product_code: ProductCode,
        body: PremiumRuleInput,
        request: Request,
        p: Principal = Depends(require_roles(ADMIN)),
        db: Session = Depends(get_db),
    ):
        rule = load_rule(db, product_code)
        document = body.to_document()
        rule.version += 1
        rule.document = document
        rule.updated_by = p.sub
        rule.updated_at = utcnow()
        db.add(
            PremiumRuleHistory(
                product_code=product_code,
                version=rule.version,
                document=document,
                updated_by=p.sub,
                updated_at=rule.updated_at,
            )
        )
        db.commit()
        audit(
            "premium.rules.update",
            service=SERVICE_NAME,
            actor=p.sub,
            role=p.role,
            resource=f"premium_rule:{product_code}",
            request_id=request_id(request),
            version=rule.version,
        )
        bus.publish(
            "premium.rules.updated",
            {"product_code": product_code, "version": rule.version, "updated_by": p.sub},
            correlation_id=request_id(request),
        )
        return rule_out(product_code, rule.version, document, p.sub, rule.updated_at)

    @router.get("/premium/rules/{product_code}/history", response_model=list[PremiumRuleOut])
    def rule_history(
        product_code: ProductCode,
        _p: Principal = Depends(require_roles(ADMIN, UNDERWRITER)),
        db: Session = Depends(get_db),
    ):
        rows = db.scalars(
            select(PremiumRuleHistory)
            .where(PremiumRuleHistory.product_code == product_code)
            .order_by(PremiumRuleHistory.version.desc())
        ).all()
        if not rows:
            raise HTTPException(404, f"No premium rule for product {product_code}")
        return [rule_out(r.product_code, r.version, r.document, r.updated_by, r.updated_at) for r in rows]

    return router
