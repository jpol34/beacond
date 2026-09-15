"""Shared filter/sort/pagination query building for the `/ui/*` history
routes in `main.py` (`GET /ui/sightings`, `GET /ui/events`). The existing
`x-api-key`-gated `/sightings`/`/events` routes build their own queries via
`_scoped_list_query` and don't use this module.
"""


class InvalidSortField(ValueError):
    """Raised when a caller-supplied sort field isn't in the allowlist.

    Never string-format a raw column name into SQL -- the whole point of
    this module is that `sort` is checked against `allowed_sort_fields`
    before it ever reaches a query string.
    """


def build_list_query(
    *,
    table: str,
    columns: str,
    conditions: list[tuple[str, object]],
    sort: str,
    dir: str,
    allowed_sort_fields: frozenset[str],
    limit: int,
    offset: int,
) -> tuple[str, list, str, list]:
    """Build a paginated rows query and a matching COUNT(*) query.

    `conditions` is a list of (sql_fragment, param) pairs ANDed together,
    e.g. `[("identifier ILIKE %s", "%foo%")]`. Returns
    `(rows_query, rows_params, count_query, count_params)`; the two queries
    share the same WHERE clause so `count_query` reports the total matching
    row count regardless of `limit`/`offset`.
    """
    if sort not in allowed_sort_fields:
        raise InvalidSortField(sort)
    direction = "DESC" if dir == "desc" else "ASC"

    where_sql = ""
    params: list = []
    if conditions:
        where_sql = " WHERE " + " AND ".join(fragment for fragment, _ in conditions)
        params = [value for _, value in conditions]

    rows_query = (
        f"SELECT {columns} FROM {table}{where_sql} "
        f"ORDER BY {sort} {direction} LIMIT %s OFFSET %s"
    )
    rows_params = [*params, limit, offset]

    count_query = f"SELECT COUNT(*) AS total FROM {table}{where_sql}"
    count_params = list(params)

    return rows_query, rows_params, count_query, count_params
