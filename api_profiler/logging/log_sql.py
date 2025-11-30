from collections import defaultdict
import os
import traceback


from django.db import connection, connections
from django.db.backends.utils import CursorDebugWrapper
import logging

from api_profiler.cache import cache

logger = logging.getLogger("root")

class LogColors:
    RESET = "\033[0m"
    CYAN = "\033[96m"
    YELLOW = "\033[93m"
    GREEN = "\033[92m"
    MAGENTA = "\033[95m"
    BOLD = "\033[1m"
    RED= "\033[91m"


class SqlLogging:

    @staticmethod
    def format_sql_logs(raw_sql: str)-> str:
        SQL_KEYWORDS = ['SELECT', 'FROM', 'WHERE', 'JOIN', 'INNER JOIN', 'LEFT JOIN', 'RIGHT JOIN',
                    'ON', 'GROUP BY', 'ORDER BY', 'LIMIT', 'OFFSET', 'AND', 'OR', 'HAVING']
        sql = raw_sql.replace('"', '').replace(',', ', ')
        for keyword in SQL_KEYWORDS:
            sql = sql.replace(keyword, f"\n{LogColors.BOLD}{keyword}{LogColors.RESET}")
        return sql.strip()

    @staticmethod
    def log_sql_queries(connection = connection,request=None, limit_sql_queries=None)->str:
        """
        Format and return a summary of SQL queries for the current request.

        Args:
            request: The Django request object.
            limit_sql_queries: The maximum number of queries to display.

        Returns:
            A formatted string summarizing the SQL queries, or None if no queries were executed.
        """
        if not connection.queries:
            return

        msg_parts = []
        q = connection.queries[-1]
        sql = q.get("sql", "").strip()
        time = float(q.get("time", 0))
        total_query_time = time
        # Display queries

        # Flag long queries
        warning_msg = ""
        if total_query_time * 1000 > int(cache.get_int("SQL_TIME_THRESHOLD_IN_MS", 1000)):
            warning_msg = f"{LogColors.YELLOW}{LogColors.BOLD} ⚠️  "
        formatted_sql = SqlLogging.format_sql_logs(sql)
        msg_parts.append(f"{LogColors.GREEN}[{len(connection.queries):03}]{LogColors.RESET}")
        msg_parts.append(f"{formatted_sql}")
        msg_parts.append(
            f"{LogColors.CYAN}  {warning_msg}Total Time: {total_query_time:.3f} sec{LogColors.RESET}\n"
        )
        return "\n".join(msg_parts)


def add_stack_trace_to_cursor(cursor_wrapper):
    original_execute = cursor_wrapper.execute

    def execute_with_stack(self, sql, params=None):
        # Call original execute (no recursion)
        result = original_execute(sql, params)
        line_sep = "-" * 80
        msg_parts = [f"\n{LogColors.CYAN}{line_sep}{LogColors.RESET}"]

        # Header
        msg_parts.append(f"{LogColors.BOLD}{LogColors.MAGENTA}SQL Queries Summary{LogColors.RESET}")
        msg_parts.append(f"{LogColors.YELLOW}Total    : {len(connection.queries)} queries{LogColors.RESET}")
        

        # Append stack trace
        if hasattr(self.db, "queries") and self.db.queries:
            stack = [
                f'File "{frame.filename}", line {frame.lineno}, in {frame.name}'
                for frame in traceback.extract_stack()
                if "site-packages" not in frame.filename
                and "lib/python" not in frame.filename
                and "django/db" not in frame.filename
            ]
            project_root = os.getcwd()
            stack = [s for s in stack if project_root in s]
            self.db.queries[-1]["stack"] = stack[-5:]
            result = SqlLogging.log_sql_queries(self.db)
            logger.info(result)
            logger.info(stack)
        msg_parts.append(f"{LogColors.CYAN}{line_sep}{LogColors.RESET}\n")
        print( "\n".join(msg_parts))

        return result

    cursor_wrapper.execute = execute_with_stack.__get__(cursor_wrapper, type(cursor_wrapper))
    return cursor_wrapper

def patch_all_connections():
    print("I am called")
    for alias in connections:
        conn = connections[alias]
        conn.make_debug_cursor = lambda cursor: add_stack_trace_to_cursor(CursorDebugWrapper(cursor, conn))