from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import Device, Employee, PPERule


def seed():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if not db.scalar(select(Device).where(Device.device_id == "safebox-01")):
            db.add(Device(device_id="safebox-01", name="SafeBox 01"))
        for name, nfc, role, sector in [
            ("Lucas", "ABC123", "Eletricista", "Manutenção"),
            ("Marina", "DEF456", "Eletricista", "Manutenção"),
            ("Rafael", "GHI789", "Soldador", "Produção"),
        ]:
            if not db.scalar(select(Employee).where(Employee.nfc_id == nfc)):
                db.add(Employee(name=name, nfc_id=nfc, role=role, sector=sector))
        if not db.scalar(select(PPERule).where(PPERule.name == "Eletricista / Manutenção")):
            db.add(PPERule(name="Eletricista / Manutenção", role="Eletricista", sector="Manutenção",
                           required_ppe=["helmet", "vest", "glasses"]))
        if not db.scalar(select(PPERule).where(PPERule.name == "Soldador / Produção")):
            db.add(PPERule(name="Soldador / Produção", role="Soldador", sector="Produção",
                           required_ppe=["helmet", "gloves", "boots"]))
        db.commit()


if __name__ == "__main__":
    seed()
