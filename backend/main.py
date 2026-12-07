

import os

import sqlite3

from datetime import datetime, timezone

from pathlib import Path



from fastapi import FastAPI, HTTPException, Request

from fastapi.exceptions import RequestValidationError

from fastapi.middleware.cors import CORSMiddleware

from fastapi.responses import FileResponse, JSONResponse

from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, ValidationError

from starlette.exceptions import HTTPException as StarletteHTTPException



from auth import (

    extract_bearer_token,

    login_user,

    logout_token,

    register_user,

    require_browser_auth,

    require_user,

)

from database import create_database, get_connection

from hashing import (

    CANONICALIZATION_VERSION,

    STARTING_HASH,

    InvalidJSON,

    calculate_hash,

    canonical_json,

    load_json,

)

from models import Event





app = FastAPI(title="Agent Recorder Backend")



_extra_origins = [

    origin.strip()

    for origin in os.environ.get("AI_INSIGHT_CORS_ORIGINS", "").split(",")

    if origin.strip()

]



app.add_middleware(

    CORSMiddleware,

    allow_origins=[

        "http://localhost:3000",

        "http://127.0.0.1:3000",

        "http://localhost:5173",

        "http://127.0.0.1:5173",

        *_extra_origins,

    ],

    allow_methods=["*"],

    allow_headers=["*"],

)



create_database()





def error(status, code, message):

    raise HTTPException(

        status_code=status,

        detail={"code": code, "message": message}

    )





@app.exception_handler(StarletteHTTPException)

def handle_error(request, exc):

    if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:

        details = exc.detail

    else:

        details = {

            "code": "REQUEST_ERROR",

            "message": "Request failed"

        }



    return JSONResponse(

        status_code=exc.status_code,

        content={"error": details}

    )





@app.exception_handler(RequestValidationError)

def handle_bad_input(request, exc):

    return JSONResponse(

        status_code=422,

        content={

            "error": {

                "code": "INVALID_EVENT",

                "message": "Invalid event information"

            }

        }

    )





def current_time():

    return datetime.now(timezone.utc).isoformat(

        timespec="milliseconds"

    ).replace("+00:00", "Z")





def format_event(row):

    return {

        "submission": load_json(row["submission"]),

        "metadata": {

            "previous_hash": row["previous_hash"],

            "event_hash": row["event_hash"],

            "canonicalization_version": row["canonicalization_version"],

            "received_at_utc": row["received_at_utc"],

        },

    }





@app.get("/health")

def health():

    return {"status": "ok"}





@app.get("/")

def home():

    if os.environ.get("AI_INSIGHT_SERVE_DASHBOARD") == "1":

        index_file = Path(__file__).resolve().parent.parent / "dashboard" / "dist" / "index.html"

        if index_file.is_file():

            return FileResponse(index_file)

    return {"message": "Backend is running"}





class AuthCredentials(BaseModel):

    username: str

    password: str





@app.post("/auth/register", status_code=201)

def auth_register(credentials: AuthCredentials):

    return register_user(credentials.username, credentials.password)





@app.post("/auth/login")

def auth_login(credentials: AuthCredentials):

    return login_user(credentials.username, credentials.password)





@app.get("/auth/me")

def auth_me(request: Request):

    return {"user": require_user(request)}





@app.post("/auth/logout")

def auth_logout(request: Request):

    logout_token(extract_bearer_token(request))

    return {"ok": True}





@app.post("/events", status_code=201)

async def save_event(request: Request):

    try:

        submission = load_json(

            (await request.body()).decode("utf-8")

        )

        event = Event.model_validate(submission)

        submission = event.model_dump(mode="json")



    except (InvalidJSON, ValidationError, UnicodeError, ValueError):

        error(422, "INVALID_EVENT", "Invalid event information")



    connection = None



    try:

        connection = get_connection()

        connection.execute("BEGIN IMMEDIATE")



        # Check for duplicate events.

        duplicate = connection.execute(

            "SELECT event_id FROM events WHERE event_id = ?",

            (event.event_id,)

        ).fetchone()



        if duplicate:

            error(409, "DUPLICATE_EVENT", "Event already exists")



        # Find the session.

        session = connection.execute(

            "SELECT * FROM sessions WHERE session_id = ?",

            (event.session_id,)

        ).fetchone()



        if session is None:

            if event.event_type != "session_start" or event.sequence_number != 1:

                error(

                    409,

                    "SESSION_NOT_STARTED",

                    "Session must start with event 1"

                )



            previous_hash = STARTING_HASH



            connection.execute(

                """

                INSERT INTO sessions (

                    session_id, sequence_number, last_hash, closed,

                    scenario_id, input_mode, started_at_utc, run_status

                )

                VALUES (?, 0, ?, 0, ?, ?, ?, NULL)

                """,

                (

                    event.session_id,

                    STARTING_HASH,

                    event.payload["scenario_id"],

                    event.payload["input_mode"],

                    event.timestamp_utc,

                )

            )



        else:

            if session["closed"]:

                error(409, "SESSION_CLOSED", "Session is already closed")



            if event.event_type == "session_start":

                error(409, "SESSION_EXISTS", "Session has already started")



            if event.sequence_number != session["sequence_number"] + 1:

                error(409, "WRONG_SEQUENCE", "Event sequence number is incorrect")



            previous_hash = session["last_hash"]



        # Create the hash and save the event.

        event_hash = calculate_hash(submission, previous_hash)

        received_at = current_time()



        connection.execute(

            """

            INSERT INTO events (

                event_id, session_id, sequence_number, event_type,

                submission, previous_hash, event_hash,

                canonicalization_version, received_at_utc

            )

            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

            """,

            (

                event.event_id,

                event.session_id,

                event.sequence_number,

                event.event_type,

                canonical_json(submission),

                previous_hash,

                event_hash,

                CANONICALIZATION_VERSION,

                received_at,

            )

        )



        # Update the session.

        finished = event.event_type == "session_end"

        run_status = event.payload["run_status"] if finished else None



        connection.execute(

            """

            UPDATE sessions

            SET sequence_number = ?,

                last_hash = ?,

                closed = ?,

                run_status = ?

            WHERE session_id = ?

            """,

            (

                event.sequence_number,

                event_hash,

                int(finished),

                run_status,

                event.session_id,

            )

        )



        connection.commit()



        # Tell the recorder the event was saved.

        return {

            "accepted": True,

            "committed": True,

            "event_id": event.event_id,

            "session_id": event.session_id,

            "sequence_number": event.sequence_number,

            "event_hash": event_hash,

            "canonicalization_version": CANONICALIZATION_VERSION,

            "received_at_utc": received_at,

        }



    except HTTPException:

        if connection:

            connection.rollback()

        raise



    except sqlite3.IntegrityError:

        if connection:

            connection.rollback()

        error(409, "EVENT_CONFLICT", "Event ID or sequence already exists")



    except sqlite3.Error as exc:

        if connection:

            connection.rollback()



        if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc).lower():

            error(503, "DATABASE_UNAVAILABLE", "Database is busy")



        error(500, "DATABASE_ERROR", "Could not save event")



    finally:

        if connection:

            connection.close()





@app.get("/sessions")

def get_sessions(request: Request):

    require_browser_auth(request)

    connection = None



    try:

        connection = get_connection()



        rows = connection.execute(

            "SELECT * FROM sessions ORDER BY started_at_utc, session_id"

        ).fetchall()



        items = []



        for row in rows:

            items.append({

                "session_id": row["session_id"],

                "scenario_id": row["scenario_id"],

                "input_mode": row["input_mode"],

                "started_at_utc": row["started_at_utc"],

                "run_status": row["run_status"],

                "closure_present": bool(row["closed"]),

            })



        return {"items": items}



    except sqlite3.Error:

        error(503, "DATABASE_UNAVAILABLE", "Could not read sessions")



    finally:

        if connection:

            connection.close()





@app.get("/sessions/{session_id}/events")

def get_session_events(session_id: str, request: Request):

    require_browser_auth(request)

    connection = None



    try:

        connection = get_connection()



        session = connection.execute(

            "SELECT session_id FROM sessions WHERE session_id = ?",

            (session_id,)

        ).fetchone()



        if not session:

            error(404, "NOT_FOUND", "Session not found")



        rows = connection.execute(

            """

            SELECT * FROM events

            WHERE session_id = ?

            ORDER BY sequence_number

            """,

            (session_id,)

        ).fetchall()



        return {

            "items": [format_event(row) for row in rows]

        }



    except sqlite3.Error:

        error(503, "DATABASE_UNAVAILABLE", "Could not read events")



    except InvalidJSON:

        error(500, "DATABASE_ERROR", "Stored event could not be read")



    finally:

        if connection:

            connection.close()





@app.get("/events/{event_id}")

def get_event(event_id: str, request: Request):

    require_browser_auth(request)

    connection = None



    try:

        connection = get_connection()



        row = connection.execute(

            "SELECT * FROM events WHERE event_id = ?",

            (event_id,)

        ).fetchone()



        if not row:

            error(404, "NOT_FOUND", "Event not found")



        return format_event(row)



    except sqlite3.Error:

        error(503, "DATABASE_UNAVAILABLE", "Could not read event")



    except InvalidJSON:

        error(500, "DATABASE_ERROR", "Stored event could not be read")



    finally:

        if connection:

            connection.close()





@app.get("/sessions/{session_id}/integrity")

def check_integrity(session_id: str, request: Request):

    require_browser_auth(request)

    connection = None



    try:

        connection = get_connection()



        session = connection.execute(

            "SELECT * FROM sessions WHERE session_id = ?",

            (session_id,)

        ).fetchone()



        if not session:

            error(404, "NOT_FOUND", "Session not found")



        rows = connection.execute(

            """

            SELECT * FROM events

            WHERE session_id = ?

            ORDER BY sequence_number

            """,

            (session_id,)

        ).fetchall()



    except sqlite3.Error:

        error(503, "DATABASE_UNAVAILABLE", "Could not check integrity")



    finally:

        if connection:

            connection.close()



    checked = 0

    previous_hash = STARTING_HASH



    def invalid():

        return {

            "session_id": session_id,

            "status": "INVALID",

            "checked_event_count": checked,

            "reason_code": "CHAIN_INVALID",

        }



    # Check each saved event.

    for number, row in enumerate(rows, start=1):

        checked += 1



        if row["sequence_number"] != number:

            return invalid()



        if row["previous_hash"] != previous_hash:

            return invalid()



        if row["canonicalization_version"] != CANONICALIZATION_VERSION:

            return invalid()



        try:

            submission = load_json(row["submission"])

            Event.model_validate(submission)

            expected_hash = calculate_hash(submission, previous_hash)



        except (InvalidJSON, ValidationError, TypeError, KeyError):

            return invalid()



        if (

            submission["event_id"] != row["event_id"]

            or submission["session_id"] != session_id

            or submission["sequence_number"] != number

            or submission["event_type"] != row["event_type"]

        ):

            return invalid()



        if number == 1 and submission["event_type"] != "session_start":

            return invalid()



        if submission["event_type"] == "session_end" and number != len(rows):

            return invalid()



        if row["event_hash"] != expected_hash:

            return invalid()



        previous_hash = expected_hash



    if not rows or len(rows) != session["sequence_number"]:

        return invalid()



    if previous_hash != session["last_hash"]:

        return invalid()



    if bool(session["closed"]) != (rows[-1]["event_type"] == "session_end"):

        return invalid()



    return {

        "session_id": session_id,

        "status": "VALID",

        "checked_event_count": checked,

        "reason_code": "CHAIN_VALID",

    }

# Connect the interactive demo page to the backend

from demo_controller import install as install_demo_controller



install_demo_controller(app)



# Serve built dashboard static assets when running in single-server VPS mode

if os.environ.get("AI_INSIGHT_SERVE_DASHBOARD") == "1":

    _assets_dir = Path(__file__).resolve().parent.parent / "dashboard" / "dist" / "assets"

    if _assets_dir.is_dir():

        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="dashboard-assets")