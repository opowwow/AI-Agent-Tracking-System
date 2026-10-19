
# Capstone Backend

This is the backend for our AI Agent Recorder project. It uses Python, FastAPI, and SQLite to store events and check their integrity.

## What It Does

- Receives events from the recorder.
- Checks that events have the correct information.
- Saves events in a SQLite database.
- Keeps events in the correct order.
- Creates hashes to help detect changes.
- Sends saved events to the dashboard.

## Files

- main.py - Runs the backend and handles API requests.
- database.py - Creates and connects to the database.
- models.py - Checks event information.
- hashing.py - Creates and checks event hashes.
- test_backend.py - Tests the backend.
- example_event.json - Example event for testing.

## How to Run

1. Open the backend folder in VS Code.
2. Open the terminal.
3. Install the packages:

    python -m pip install -r requirements.txt

4. Start the backend:

    python -m uvicorn main:app --reload

5. Open this link in your browser:

    http://127.0.0.1:8000/docs

Press Ctrl + C in the terminal to stop the server.

The database will be created automatically if it does not exist.

## API Endpoints

POST /events
- Receives and saves an event.
- Returns HTTP 201 with an acknowledgement after saving.

GET /sessions
- Returns the list of recorded sessions.

GET /sessions/{session_id}/events
- Returns the events for one session.

GET /events/{event_id}
- Returns one specific event.

GET /sessions/{session_id}/integrity
- Checks whether the stored event hashes are valid.

## Connecting Other Parts

Shane's recorder sends events to POST /events using the team event format. The backend checks the event and returns an acknowledgement after saving it.

Haasin's dashboard uses the GET endpoints to display sessions, events, and integrity results.

The API runs locally at:

http://127.0.0.1:8000

## Testing

Run the tests with:

    python -m pytest -q

The current local tests cover event saving, duplicate events, event ordering, reading events, and hash checking.

You can also test events manually using the /docs page and example_event.json.

Each new session must start with sequence number 1 and a session_start event. Use new UUIDs when starting another test session.

## Notes

- Events must be sent in order.
- Duplicate event IDs are rejected.
- Events cannot be added after a session ends.
- The backend uses the py-json-v1 hash format.
- Hashes help detect changes but do not prevent every type of tampering.
- The team's official contract examples still need to be checked before final integration.
