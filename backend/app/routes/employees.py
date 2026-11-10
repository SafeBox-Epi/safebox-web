from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Employee
from ..schemas import EmployeeInput, EmployeeOut, normalize_nfc
from ..security import require_admin, require_admin_or_device

router = APIRouter(prefix="/api/employees", tags=["employees"])


@router.get("", response_model=list[EmployeeOut], dependencies=[Depends(require_admin)])
def list_employees(db: Session = Depends(get_db)):
    return db.scalars(select(Employee).order_by(Employee.name)).all()


@router.post("", response_model=EmployeeOut, status_code=201, dependencies=[Depends(require_admin)])
def add_employee(body: EmployeeInput, db: Session = Depends(get_db)):
    employee = Employee(**body.model_dump())
    db.add(employee)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "NFC já cadastrado") from None
    db.refresh(employee)
    return employee


@router.get("/nfc/{nfc_id}", response_model=EmployeeOut, dependencies=[Depends(require_admin_or_device)])
def get_by_nfc(nfc_id: str, db: Session = Depends(get_db)):
    employee = db.scalar(select(Employee).where(Employee.nfc_id == normalize_nfc(nfc_id)))
    if employee is None:
        raise HTTPException(404, "NFC desconhecido")
    return employee


@router.get("/{employee_id}", response_model=EmployeeOut, dependencies=[Depends(require_admin)])
def get_employee(employee_id: int, db: Session = Depends(get_db)):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(404, "Colaborador não encontrado")
    return employee


@router.put("/{employee_id}", response_model=EmployeeOut, dependencies=[Depends(require_admin)])
def update_employee(employee_id: int, body: EmployeeInput, db: Session = Depends(get_db)):
    employee = get_employee(employee_id, db)
    for key, value in body.model_dump().items():
        setattr(employee, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "NFC já cadastrado") from None
    db.refresh(employee)
    return employee


@router.delete("/{employee_id}", status_code=204, dependencies=[Depends(require_admin)])
def deactivate_employee(employee_id: int, db: Session = Depends(get_db)):
    employee = get_employee(employee_id, db)
    employee.active = False
    db.commit()
