import argparse
import csv
import getpass
import logging
import sys
from datetime import date, timedelta

from sqlalchemy import select, text

from losshunter.config import settings
from losshunter.db import SessionLocal, create_tables

logger = logging.getLogger("losshunter.cli")

PLANT_TABLES = ["alerts", "corrections", "losses", "rules", "reports", "shift_metrics",
                "shift_notes", "bills", "meter_readings", "production_counts", "events"]


def _read_csv(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def cmd_init_db(args) -> None:
    # Creates the tables and syncs machines from factory.yaml once the factory is set up
    from losshunter.detect import sync_machines
    from losshunter.factory import factory_configured, load_factory

    create_tables()
    if factory_configured():
        with SessionLocal() as db:
            sync_machines(db, load_factory())
        print("Database ready")
    else:
        print("Database ready. The factory is not set up yet: log in as an admin to open the Setup page.")


def cmd_clear_data(args) -> None:
    # Removes demo or test data before connecting real machines; users, factory settings and the audit log stay
    from losshunter.audit import audit
    from losshunter.detect import sync_machines
    from losshunter.factory import factory_configured, load_factory

    if not args.yes:
        print("This deletes every machine event, count, meter reading, shift note, bill, loss, correction, rule, "
              "alert and report.\nUsers, factory settings and the audit log are kept.\n"
              "Run 'python -m losshunter.cli clear-data --yes' to go ahead.")
        sys.exit(1)
    create_tables()
    with SessionLocal() as db:
        counts = {table: db.scalar(text(f"SELECT count(*) FROM {table}")) for table in PLANT_TABLES}
        db.execute(text(f"TRUNCATE {', '.join(PLANT_TABLES)} RESTART IDENTITY CASCADE"))
        db.commit()
        if factory_configured():
            sync_machines(db, load_factory())
        audit(db, "data.clear", None, target="plant data", email="command line", detail={"rows_deleted": counts})
    for table, count in counts.items():
        print(f"  {table:<18} {count:>7} rows deleted")
    print("Plant data cleared. Users, factory settings and the audit log are kept.")


def cmd_simulate(args) -> None:
    # Regenerates all mock data, loads it through ingestion and runs detection
    from losshunter.detect import run_detection, sync_machines
    from losshunter.factory import factory_configured, load_factory, save_factory
    from losshunter.ingest.pipeline import ingest_rows
    from losshunter.simulator import END, START, generate, write_bill_images, write_upload_samples

    # The demo data only fits the demo factory, so its settings become the active ones
    factory = load_factory(settings.demo_factory_config_path)
    if factory_configured() and load_factory().model_dump() != factory.model_dump():
        if not args.replace_config:
            print("Your factory settings are not the demo factory. 'simulate' would replace them with the demo "
                  "factory and replace all plant data with demo data.\n"
                  "Run 'python -m losshunter.cli simulate --replace-config' to go ahead "
                  "(your settings are kept in config/history).")
            sys.exit(1)
    if not factory_configured() or load_factory().model_dump() != factory.model_dump():
        save_factory(factory)
        print("Demo factory settings installed in config/factory.yaml")

    create_tables()
    out_dir = settings.data_dir / "sim"
    print("Generating 3 months of mock data...")
    files = generate(factory, out_dir)
    write_bill_images(files["bills"], settings.data_dir / "samples" / "bills")
    write_upload_samples(factory, settings.data_dir / "samples")
    with SessionLocal() as db:
        db.execute(text(f"TRUNCATE {', '.join(PLANT_TABLES)} RESTART IDENTITY CASCADE"))
        db.commit()
        sync_machines(db, factory)
        for kind in ["events", "counts", "meter", "notes", "bills"]:
            rows = _read_csv(out_dir / f"{kind}.csv")
            summary = ingest_rows(db, kind, rows, "simulator")
            print(f"  {kind:<7} {summary.inserted:>6} stored, {summary.rejected} rejected, "
                  f"{summary.quarantined} quarantined")
        print("Detecting losses...")
        result = run_detection(db, START, END)
    print(f"Done: {result['metrics']} shift metrics, {result['losses']} losses, {result['urgent']} urgent")
    print("Urgent alerts for simulated history are not sent automatically. Run 'alerts' to send them.")


def cmd_detect(args) -> None:
    from losshunter.detect import run_detection

    start = date.fromisoformat(args.start) if args.start else date.today() - timedelta(days=1)
    end = date.fromisoformat(args.end) if args.end else date.today()
    with SessionLocal() as db:
        print(run_detection(db, start, end))


def cmd_analyse(args) -> None:
    # Runs the AI cause finder on pending losses
    from losshunter.ai.cause_finder import analyse_pending

    with SessionLocal() as db:
        results = analyse_pending(db, limit=args.limit, loss_ids=args.ids or None, force=args.force)
    counts: dict[str, int] = {}
    for item in results:
        counts[item["analysis_status"]] = counts.get(item["analysis_status"], 0) + 1
    print(f"Analysed {len(results)} losses: {counts}")


def cmd_alerts(args) -> None:
    from losshunter.notify.alerts import send_pending_alerts

    with SessionLocal() as db:
        sent = send_pending_alerts(db, since=date.fromisoformat(args.since) if args.since else None)
    print(f"Sent {len(sent)} urgent alerts")


def cmd_report(args) -> None:
    from losshunter.reports import build_monthly, build_weekly, deliver_report

    with SessionLocal() as db:
        if args.kind == "monthly":
            year, month = (int(part) for part in args.period.split("-"))
            report = build_monthly(db, year, month)
        else:
            report = build_weekly(db, date.fromisoformat(args.period))
        if args.send:
            deliver_report(db, report)
        print(report.text)


def cmd_create_user(args) -> None:
    # Creates a verified user from the command line, for the first admin account
    from losshunter.auth.service import create_user_direct

    password = args.password or getpass.getpass("Password: ")
    lines = [code.strip() for code in (args.lines or "").split(",") if code.strip()]
    with SessionLocal() as db:
        user = create_user_direct(db, args.email, args.name, password, args.role, lines)
    print(f"Created {user.role} {user.email}")


def cmd_seed_demo(args) -> None:
    # Creates demo accounts for each role
    from losshunter.auth.service import create_user_direct
    from losshunter.models import User

    accounts = [
        ("admin@serimaju.example.com", "Aisyah Admin", "admin", []),
        ("manager@serimaju.example.com", "Daniel Manager", "manager", []),
        ("supervisor.l2@serimaju.example.com", "Siti Supervisor", "supervisor", ["L2"]),
        ("supervisor.l1@serimaju.example.com", "Kumar Supervisor", "supervisor", ["L1", "L3"]),
    ]
    with SessionLocal() as db:
        for email, name, role, lines in accounts:
            if db.scalar(select(User).where(User.email == email)):
                print(f"  exists  {email}")
                continue
            create_user_direct(db, email, name, args.password, role, lines)
            print(f"  created {role:<10} {email}")


def cmd_export_eval(args) -> None:
    from losshunter.learning import export_eval_cases

    with SessionLocal() as db:
        path = export_eval_cases(db)
    print(f"Wrote {path}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="losshunter", description="LossHunter AI command line")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Create tables").set_defaults(func=cmd_init_db)

    p = sub.add_parser("simulate", help="Install the demo factory, regenerate all mock data and detect losses")
    p.add_argument("--replace-config", action="store_true", help="Replace your own factory settings with the demo factory")
    p.set_defaults(func=cmd_simulate)

    p = sub.add_parser("clear-data", help="Delete all plant data, keeping users, settings and the audit log")
    p.add_argument("--yes", action="store_true", help="Confirm that all plant data should be deleted")
    p.set_defaults(func=cmd_clear_data)

    p = sub.add_parser("detect", help="Detect losses for a date range")
    p.add_argument("--start")
    p.add_argument("--end")
    p.set_defaults(func=cmd_detect)

    p = sub.add_parser("analyse", help="Run the AI cause finder on pending losses")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--ids", type=int, nargs="*")
    p.add_argument("--force", action="store_true", help="Re-analyse losses that already have a cause")
    p.set_defaults(func=cmd_analyse)

    p = sub.add_parser("alerts", help="Send urgent alerts that have not been sent yet")
    p.add_argument("--since", help="Only losses on or after this date (YYYY-MM-DD)")
    p.set_defaults(func=cmd_alerts)

    p = sub.add_parser("report", help="Build a monthly or weekly report")
    p.add_argument("kind", choices=["monthly", "weekly"])
    p.add_argument("period", help="YYYY-MM for monthly, week start YYYY-MM-DD for weekly")
    p.add_argument("--send", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("create-user", help="Create a verified user")
    p.add_argument("email")
    p.add_argument("--name", default="Administrator")
    p.add_argument("--role", default="admin", choices=["supervisor", "manager", "admin"])
    p.add_argument("--lines", help="Comma-separated line codes for supervisors")
    p.add_argument("--password")
    p.set_defaults(func=cmd_create_user)

    p = sub.add_parser("seed-demo", help="Create demo accounts for each role")
    p.add_argument("--password", required=True)
    p.set_defaults(func=cmd_seed_demo)

    sub.add_parser("export-eval", help="Write corrections to the evaluation set").set_defaults(func=cmd_export_eval)
    return parser


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
