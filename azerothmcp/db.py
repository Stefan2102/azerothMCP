#!/usr/bin/env python3
#
# This file is part of the AzerothCore Project. See AUTHORS file for Copyright information
#
# This program is free software; you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation; either version 2 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with
# this program. If not, see <http://www.gnu.org/licenses/>.
#
"""
Database connection and query execution for AzerothCore MCP Server.
"""

import re
from collections import defaultdict
from contextlib import contextmanager

import mysql.connector
from mysql.connector import Error
from mysql.connector.constants import ClientFlag

from .config import DB_CONFIG, DB_NAMES, READ_ONLY

READ_STATEMENTS = ("SELECT", "SHOW", "DESC", "EXPLAIN", "WITH", "(")

# These reach files of the database host, which a read-only session does not prevent
FILE_ACCESS = re.compile(r"\b(OUTFILE|DUMPFILE|LOAD_FILE)\b", re.IGNORECASE)

# Connecting takes far longer than a typical query, so read-only connections stay open.
# Tools run in parallel threads: a connection is in this list only while nobody uses it.
MAX_IDLE_CONNECTIONS = 8
_idle_connections = defaultdict(list)


def get_db_connection(database: str = "world", read_only: bool = READ_ONLY):
    """Create a database connection to specified AzerothCore database."""
    db_name = DB_NAMES.get(database, database)
    # The check in execute_query only sees the start of the text, so without this
    # "SELECT 1; DELETE ..." would still run its second statement.
    options = {"client_flags": [-ClientFlag.MULTI_STATEMENTS]} if read_only else {}
    try:
        connection = mysql.connector.connect(
            host=DB_CONFIG["host"],
            port=DB_CONFIG["port"],
            user=DB_CONFIG["user"],
            password=DB_CONFIG["password"],
            database=db_name,
            # A reused connection must see new data, not the state of its first query
            autocommit=read_only,
            **options,
        )
        if read_only:
            with connection.cursor() as cursor:
                cursor.execute("SET SESSION TRANSACTION READ ONLY")
        return connection
    except Error as e:
        raise Exception(f"Failed to connect to database {db_name}: {e}")


@contextmanager
def _read_connection(database: str):
    """An open read-only connection, given back for the next query afterwards."""
    idle = _idle_connections[database]
    connection = None
    while connection is None:
        try:
            connection = idle.pop()
        except IndexError:
            connection = get_db_connection(database, read_only=True)
            break
        # The server closes idle connections, and a restart closes all of them
        if not connection.is_connected():
            connection.close()
            connection = None
    try:
        yield connection
    finally:
        if len(idle) < MAX_IDLE_CONNECTIONS:
            idle.append(connection)
        else:
            connection.close()


def _read(query: str, database: str, params: tuple | None, max_rows: int | None) -> list[dict]:
    with _read_connection(database) as connection, connection.cursor(dictionary=True) as cursor:
        # The server stops at this number of rows, unless the query has its own LIMIT
        cursor.execute(f"SET SESSION sql_select_limit = {max_rows or 'DEFAULT'}")
        cursor.execute(query, params)
        return cursor.fetchall()


def execute_query(query: str, database: str = "world", params: tuple = None,
                  read_only: bool = READ_ONLY, max_rows: int = None) -> list[dict]:
    """Execute a query and return results as list of dicts."""
    query_upper = query.strip().upper()
    is_read_query = query_upper.startswith(READ_STATEMENTS)

    if read_only:
        if not is_read_query:
            raise ValueError("Only SELECT, SHOW, DESCRIBE, EXPLAIN and WITH queries are allowed (read-only mode). Set READ_ONLY=false to enable write operations.")
        if FILE_ACCESS.search(query):
            raise ValueError("OUTFILE, DUMPFILE and LOAD_FILE are not allowed (read-only mode).")

    # With write access, WITH can also start an UPDATE or DELETE
    if read_only or (is_read_query and not query_upper.startswith("WITH")):
        return _read(query, database, params, max_rows)

    connection = get_db_connection(database, read_only=False)
    try:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(query, params)
            if cursor.with_rows:
                return cursor.fetchall()
            connection.commit()
            return [{"affected_rows": cursor.rowcount, "last_insert_id": cursor.lastrowid}]
    finally:
        connection.close()
