
# Backend Test Results

Date: October 13, 2026

## Test Results

Command: python -m pytest -q

Result: 30 passed

## What Was Tested

- Events save correctly with HTTP 201.
- The backend returns the required acknowledgement.
- Duplicate events are rejected.
- Events must be submitted in order.
- Invalid event information is rejected.
- Error responses use the correct format.
- Empty actor IDs are rejected.
- Invalid observations are rejected.
- Execution events must come from the correct source.
- Sessions and events can be retrieved.
- Event hashes match the reference example.
- Changed events are detected.
- Integrity responses use the correct fields.
- Shared contract examples pass.

## Current Status

The backend is working and passed all 30 tests.

The next step is connecting it with the recorder, verifier, and dashboard for the midterm demonstration.
