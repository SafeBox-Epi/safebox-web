from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Device, Inspection
from ..security import require_admin
from .devices import device_view

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"], dependencies=[Depends(require_admin)])


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    counts = dict(db.execute(select(Inspection.status, func.count()).group_by(Inspection.status)).all())
    total = sum(counts.values())
    compliant = counts.get("compliant", 0)
    non_compliant = counts.get("non_compliant", 0)
    completed = compliant + non_compliant
    devices = [device_view(d) for d in db.scalars(select(Device)).all()]
    online = sum(d["status"] == "online" for d in devices)
    return {"total_inspections": total, "compliant": compliant, "non_compliant": non_compliant,
            "compliance_rate": round(compliant * 100 / completed, 1) if completed else 0,
            "devices_online": online, "devices_offline": len(devices) - online}
