from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import PPERule
from ..schemas import PPE_ITEMS, RuleInput, RuleOut
from ..security import require_admin
from ..services.inspection import supported_ppe
from ..vision.base import VisionProvider
from ..vision.factory import get_vision_provider

router = APIRouter(prefix="/api/ppe-rules", tags=["ppe-rules"], dependencies=[Depends(require_admin)])


@router.get("/capabilities")
def capabilities(provider: VisionProvider = Depends(get_vision_provider)):
    supported = supported_ppe(provider)
    return {"vision_provider": settings.vision_provider,
            "supported_ppe": [label for label in PPE_ITEMS if label in supported]}


@router.get("", response_model=list[RuleOut])
def list_rules(db: Session = Depends(get_db)):
    return db.scalars(select(PPERule).order_by(PPERule.name)).all()


@router.post("", response_model=RuleOut, status_code=201)
def add_rule(body: RuleInput, db: Session = Depends(get_db)):
    rule = PPERule(**body.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.get("/{rule_id}", response_model=RuleOut)
def get_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.get(PPERule, rule_id)
    if rule is None:
        raise HTTPException(404, "Regra não encontrada")
    return rule


@router.put("/{rule_id}", response_model=RuleOut)
def update_rule(rule_id: int, body: RuleInput, db: Session = Depends(get_db)):
    rule = get_rule(rule_id, db)
    for key, value in body.model_dump().items():
        setattr(rule, key, value)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = get_rule(rule_id, db)
    db.delete(rule)
    db.commit()
