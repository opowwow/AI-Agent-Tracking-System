# AI Black Box — Forensics Dashboard

The web frontend for **AI Black Box**, an AI agent tracking system and flight recorder. This dashboard allows you to monitor and investigate AI agent runs — exploring recorded sessions, reviewing chronological event timelines, inspecting tool executions, and verifying cryptographic chain integrity.

---

## Tech Stack

- **React 18** with **TypeScript**
- **Vite** (build tool & dev server)
- **Tailwind CSS** (dark observability theme)
- **Lucide React** (icons)
- **Vitest** & **React Testing Library** (unit and component tests)

---

## Prerequisites

- **Node.js** 18+ (tested on Node 22)
- **npm** 9+
- **Python** 3.10+ (to run the backend API)

---

## How to Run

### Step 1: Start the Backend

The frontend connects to the FastAPI backend running on port `8000`.

Verify the backend is running by opening `http://127.0.0.1:8000/docs` in your browser.

### Step 2: (Optional) Seed Demo Data

### Step 3: Start the Dashboard

From the project root:

```bash
cd dashboard
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## Available Scripts

In the `dashboard/` directory, you can run:

| Command              | Description                                                              |
| -------------------- | ------------------------------------------------------------------------ |
| `npm run dev`        | Starts the Vite development server at `http://localhost:5173`            |
| `npm test`           | Runs all 32 automated tests with Vitest                                  |
| `npm run test:watch` | Runs tests in interactive watch mode                                     |
| `npm run build`      | Compiles TypeScript and creates an optimized production build in `dist/` |
| `npm run preview`    | Serves the production build locally to verify before deploy              |

---

## Configuration

By default, the dashboard expects the backend at `http://127.0.0.1:8000`.

To change this, edit `.env` in the `dashboard/` directory:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

---

## Features & Views

- **Overview:** Live session statistics (total sessions, completed runs, in-flight runs) and backend connectivity health check.
- **Session Explorer:** Filter and search recorded sessions by scenario ID, input mode, or run status (`COMPLETE`, `ACTIVE`, `FAILED`).
- **Event Timeline:** Visual chronological feed of session events with event type badges (`session_start`, `action_request`, `permission_decision`, `human_approval`, `execution_result`, `observation`, `verification`, `session_end`) and hash link indicators.
- **Event Inspector:** Slide-out drawer showing full event metadata, tool call parameters, security verdicts, cryptographic SHA-256 hashes, and raw JSON.
- **Integrity Audit:** Live cryptographic verification fetched directly from `GET /sessions/{session_id}/integrity` — displaying whether the hash chain is intact (`VALID`) or has been tampered with (`INVALID`).

---

## Backend Endpoints Used

The dashboard communicates exclusively with these 4 backend endpoints:

| Method | Endpoint                           | Usage                                           |
| ------ | ---------------------------------- | ----------------------------------------------- |
| `GET`  | `/sessions`                        | Lists all recorded sessions                     |
| `GET`  | `/sessions/{session_id}/events`    | Fetches chronological events for a session      |
| `GET`  | `/events/{event_id}`               | Fetches detailed metadata for a single event    |
| `GET`  | `/sessions/{session_id}/integrity` | Fetches cryptographic chain verification result |

No client-side hash fabrication is performed; the dashboard presents ground truth from the backend.
