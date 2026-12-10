

import sqlite3

from pathlib import Path



DATABASE_PATH = Path(__file__).with_name("events.db")





def get_connection():

    connection = sqlite3.connect(DATABASE_PATH, timeout=10)

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    return connection





def create_database():

    connection = get_connection()



    try:

        # Keep track of each recording session

        connection.execute("""

            CREATE TABLE IF NOT EXISTS sessions (

                session_id TEXT PRIMARY KEY,

                sequence_number INTEGER NOT NULL,

                last_hash TEXT NOT NULL,

                closed INTEGER NOT NULL DEFAULT 0,

                scenario_id TEXT NOT NULL,

                input_mode TEXT NOT NULL,

                started_at_utc TEXT NOT NULL,

                run_status TEXT

            )

        """)



        # Store the events and their hashes

        connection.execute("""

            CREATE TABLE IF NOT EXISTS events (

                event_id TEXT PRIMARY KEY,

                session_id TEXT NOT NULL,

                sequence_number INTEGER NOT NULL,

                event_type TEXT NOT NULL,

                submission TEXT NOT NULL,

                previous_hash TEXT NOT NULL,

                event_hash TEXT NOT NULL,

                canonicalization_version TEXT NOT NULL,

                received_at_utc TEXT NOT NULL,

                UNIQUE(session_id, sequence_number),

                FOREIGN KEY(session_id) REFERENCES sessions(session_id)

            )

        """)



        # Store registered user accounts

        connection.execute("""

            CREATE TABLE IF NOT EXISTS users (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                username TEXT UNIQUE NOT NULL,

                display_name TEXT NOT NULL,

                password_salt TEXT NOT NULL,

                password_hash TEXT NOT NULL,

                role TEXT NOT NULL DEFAULT 'user',

                created_at_utc TEXT NOT NULL

            )

        """)



        # Store active authentication session tokens (hashed)

        connection.execute("""

            CREATE TABLE IF NOT EXISTS auth_sessions (

                token_hash TEXT PRIMARY KEY,

                user_id INTEGER NOT NULL,

                created_at_utc TEXT NOT NULL,

                expires_at_utc TEXT NOT NULL,

                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE

            )

        """)



        connection.commit()



    finally:

        connection.close()



    from auth import ensure_default_admin

    ensure_default_admin()





if __name__ == "__main__":

    create_database()

    print("Database is ready.")

