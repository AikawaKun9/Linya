"""The REST API: JSON under /api/v1 (Week 6)."""
import re

from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from werkzeug.exceptions import HTTPException

from models import Service, Ticket, Visitor, Window, db
from queries import call_next, queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")

STATUSES = {"waiting", "called", "served", "no-show", "left"}


def problem(status, title, errors=None):
    """Every API error has the same shape: {"title": ..., "status": ..., "errors": {...}}."""
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(e):
    return problem(e.code, e.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(e):
    # A wrong URL or method never reaches the blueprint, so catch it app-wide
    # and answer in JSON only for API paths. Other pages keep Flask's HTML page.
    if request.path.startswith(api.url_prefix):
        return problem(e.code, e.name)
    return e


@api.errorhandler(Exception)
def server_error(e):
    db.session.rollback()
    current_app.logger.exception(e)  # the real error goes to my terminal only
    return problem(500, "Something went wrong.")


# ---------- serializers: exactly which fields leave the server ----------

def service_json(s):
    return {"id": s.id, "name": s.name, "avg_minutes": s.avg_minutes}


def window_json(w):
    return {"id": w.id, "number": w.number}


def ticket_json(t):
    position, in_line = queue_position(t.id)
    return {
        "id": t.id,
        "status": t.status,
        "is_priority": t.is_priority,
        "service_id": t.service_id,
        "service": t.service.name,
        "window": t.window.number if t.window else None,
        "position": position,
        "in_line": in_line,
        "created_at": t.created_at.isoformat(),
        "called_at": t.called_at.isoformat() if t.called_at else None,
    }


def int_arg(name, default):
    """Read a whole-number query parameter. Returns (value, error message or None)."""
    raw = request.args.get(name)
    if raw is None:
        return default, None
    try:
        return int(raw), None
    except ValueError:
        return None, f"'{name}' must be a whole number."


def is_whole_number(value):
    # In Python, True is also an int, so booleans must be refused on purpose.
    return isinstance(value, int) and not isinstance(value, bool)


# ---------- read endpoints ----------

@api.get("/services")
def list_services():
    stmt = db.select(Service).filter_by(active=True).order_by(Service.name)
    return [service_json(s) for s in db.session.scalars(stmt)]


@api.get("/windows")
def list_windows():
    stmt = db.select(Window).order_by(Window.number)
    return [window_json(w) for w in db.session.scalars(stmt)]


@api.get("/windows/<int:window_id>")
def get_window(window_id):
    return window_json(db.get_or_404(Window, window_id))


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in STATUSES:
        return problem(400, f"Unknown status '{status}'.")
    limit, bad_limit = int_arg("limit", 20)
    offset, bad_offset = int_arg("offset", 0)
    service_id, bad_service = int_arg("service_id", None)
    bad = bad_limit or bad_offset or bad_service
    if bad:
        return problem(400, bad)
    limit = min(max(limit, 1), 100)  # never more than 100 at a time
    offset = max(offset, 0)

    base = db.select(Ticket).filter_by(status=status)
    if service_id is not None:
        base = base.filter_by(service_id=service_id)
    total = db.session.scalar(db.select(func.count()).select_from(base.subquery()))

    if status == "waiting":  # the queue order: priority first, then oldest
        order = (Ticket.is_priority.desc(), Ticket.created_at, Ticket.id)
    else:                    # newest first, with id as the tiebreaker
        order = (Ticket.created_at.desc(), Ticket.id.desc())
    items = db.session.scalars(
        base.options(selectinload(Ticket.service), selectinload(Ticket.window))
            .order_by(*order).limit(limit).offset(offset)).all()
    return {"items": [ticket_json(t) for t in items],
            "total": total, "limit": limit, "offset": offset}


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    return ticket_json(db.get_or_404(Ticket, ticket_id))


# ---------- create: join the queue ----------

def validate_ticket(data):
    """Return a dict of field errors. Empty means the body is valid."""
    errors = {}

    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        errors["name"] = "Required, up to 80 characters."

    student_id = data.get("student_id")
    if student_id not in (None, "") and not (
            isinstance(student_id, str) and re.fullmatch(r"\d{4}-\d{4}", student_id)):
        errors["student_id"] = "Optional. Use the format YYYY-#### (for example 2022-0457)."

    if "is_priority" in data and not isinstance(data["is_priority"], bool):
        errors["is_priority"] = "Must be true or false."

    service_id = data.get("service_id")
    if not is_whole_number(service_id):
        errors["service_id"] = "Required whole number."
    else:
        s = db.session.get(Service, service_id)
        if s is None or not s.active:
            errors["service_id"] = "No such service."
    return errors


@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)

    student_id = data.get("student_id") or None
    visitor = None
    if student_id:
        visitor = db.session.scalar(db.select(Visitor).filter_by(student_id=student_id))
    if visitor is None:
        visitor = Visitor(name=data["name"].strip(), student_id=student_id)

    service = db.session.get(Service, data["service_id"])
    t = Ticket(visitor=visitor, service=service,
               is_priority=data.get("is_priority", False))
    db.session.add(t)
    try:
        db.session.commit()
    except IntegrityError:
        # Two requests with the same new student ID at the same moment:
        # the UNIQUE constraint refused the second one.
        db.session.rollback()
        return problem(409, "Could not save the ticket. Please try again.")
    return ticket_json(t), 201, {"Location": url_for("api.get_ticket", ticket_id=t.id)}


# ---------- change: serve, no-show or leave ----------

# The allowed status changes. Calling a ticket is not here: it needs a window
# and a row lock, so it only happens through POST /services/{id}/call-next.
NEXT = {"waiting": {"left"},
        "called": {"served", "no-show", "left"}}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "status" not in data:
        return problem(422, "Invalid change.", {"status": "Required."})
    new = data["status"]
    if not isinstance(new, str) or new not in STATUSES:
        return problem(422, "Invalid change.",
                       {"status": f"Must be one of {sorted(STATUSES)}."})
    if new == "called":
        return problem(409, "Use POST /api/v1/services/{id}/call-next to call a ticket.")
    if new not in NEXT.get(t.status, set()):
        return problem(409, f"Cannot go from {t.status} to {new}.")
    t.status = new
    t.finished_at = func.now()
    db.session.commit()
    return ticket_json(t)


# ---------- delete and call next ----------

@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    """Hard delete, for a ticket made by mistake. Same rule as the staff page."""
    t = db.get_or_404(Ticket, ticket_id)
    visitor = t.visitor
    db.session.delete(t)
    db.session.flush()
    # Do not keep a visitor with no tickets: it is personal data with no purpose.
    others = db.session.scalar(
        db.select(func.count()).select_from(Ticket).where(Ticket.visitor_id == visitor.id))
    if others == 0:
        db.session.delete(visitor)
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    db.get_or_404(Service, service_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    number = data.get("window")
    window = None
    if is_whole_number(number):
        window = db.session.scalar(db.select(Window).filter_by(number=number))
    if window is None:
        return problem(422, "Invalid window.",
                       {"window": "Required. Must be an existing window number."})
    t = call_next(window, service_id)  # the same locking query as the staff page
    if t is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(t)


# ---------- my setting's own resource: windows ----------

@api.post("/windows")
def create_window():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    number = data.get("number")
    if not is_whole_number(number) or not 1 <= number <= 99:
        return problem(422, "Invalid window.",
                       {"number": "Required whole number from 1 to 99."})
    if db.session.scalar(db.select(Window).filter_by(number=number)) is not None:
        return problem(409, f"Window {number} already exists.")
    w = Window(number=number)
    db.session.add(w)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, f"Window {number} already exists.")
    return window_json(w), 201, {"Location": url_for("api.get_window", window_id=w.id)}