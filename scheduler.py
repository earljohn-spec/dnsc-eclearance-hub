import argparse
import asyncio
import time
from sqlalchemy import select
from core.database import SessionLocal, Base, engine
from core.models import ClearanceRecord, OfficeType, ClearanceStatus
from importers.pipeline import fetch_all_registrar_students, process_registrar_records, scan_drop_folder
from security.crypto import mask_student_id


async def run_scheduled_cycle(poll_registrar: bool = True) -> dict:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        reg_stats = {"skipped": 1}
        if poll_registrar:
            try:
                raw_students = await fetch_all_registrar_students()
                reg_stats = process_registrar_records(db, raw_students)
            except Exception as exc:
                reg_stats = {"error": str(exc)}

        drop_stats = scan_drop_folder(db)

        print("\n=== DNSC e-CLEARANCE HUB: SCHEDULED HOLD SUMMARY (R2) ===")
        hold_summary = {}
        for off in OfficeType:
            holds = db.scalars(
                select(ClearanceRecord).where(
                    ClearanceRecord.office == off,
                    ClearanceRecord.status == ClearanceStatus.HOLD,
                )
            ).all()
            hold_summary[off.value] = len(holds)
            print(f"[{off.value}] Active Holds: {len(holds)}")
            for h in holds[:3]:
                print(f"   -> Student {mask_student_id(h.student_id)}: {h.remarks}")

        return {"registrar": reg_stats, "drop_folder": drop_stats, "hold_summary": hold_summary}


def main():
    parser = argparse.ArgumentParser(description="DNSC e-Clearance Scheduled Ingestion & HOLD Summary")
    parser.add_argument("--once", action="store_true", help="Run a single ingestion cycle and exit")
    parser.add_argument("--interval", type=int, default=300, help="Polling interval in seconds")
    parser.add_argument("--no-registrar", action="store_true", help="Skip Registrar API poll")
    args = parser.parse_args()

    if args.once:
        asyncio.run(run_scheduled_cycle(poll_registrar=not args.no_registrar))
    else:
        print(f"Starting scheduled ingestion daemon (every {args.interval}s)...")
        while True:
            asyncio.run(run_scheduled_cycle(poll_registrar=not args.no_registrar))
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
