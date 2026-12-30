import sqlite3
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from .db import LEVELS, connect, init_db


class Item(BaseModel):
    """Request body for POST and PUT, the same for all four levels."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    description: str = Field("", max_length=1000)


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="Meta-Data API", version="1.0.0", lifespan=lifespan)


def get_db():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def find_parent_id(conn, depth, ids):
    """Check every parent in the URL belongs to the one before it; return the last id."""
    parent_id = 0
    for level in LEVELS[:depth]:
        item_id = ids[f"{level}_id"]
        found = conn.execute(
            f"SELECT 1 FROM {level} WHERE id = ? AND parent_id = ?", (item_id, parent_id)
        ).fetchone()
        if not found:
            raise HTTPException(404, f"{level} {item_id} not found")
        parent_id = item_id
    return parent_id


def add_crud_routes(depth):
    """Register GET, POST, PUT and DELETE for one level of the hierarchy."""
    level = LEVELS[depth]
    collection = "/api/v1" + "".join(f"/{p}/{{{p}_id}}" for p in LEVELS[:depth]) + f"/{level}"
    single = f"{collection}/{{{level}_id}}"

    def path_ids(request):
        try:
            ids = {key: int(value) for key, value in request.path_params.items()}
        except ValueError:
            raise HTTPException(422, "ids must be integers")
        if any(not 0 < value < 2**63 for value in ids.values()):
            raise HTTPException(422, "ids must be positive integers")
        return ids

    def fetch(conn, parent_id, item_id):
        row = conn.execute(
            f"SELECT id, name, description FROM {level} WHERE id = ? AND parent_id = ?",
            (item_id, parent_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, f"{level} {item_id} not found")
        return dict(row)

    def save(conn, sql, values):
        try:
            with conn:
                return conn.execute(sql, values)
        except sqlite3.IntegrityError:
            raise HTTPException(409, f"{level} with this name already exists, or its parent was removed")

    def list_items(request: Request, conn=Depends(get_db)):
        parent_id = find_parent_id(conn, depth, path_ids(request))
        rows = conn.execute(
            f"SELECT id, name, description FROM {level} WHERE parent_id = ? ORDER BY id",
            (parent_id,),
        )
        return [dict(row) for row in rows]

    def get_item(request: Request, conn=Depends(get_db)):
        ids = path_ids(request)
        parent_id = find_parent_id(conn, depth, ids)
        return fetch(conn, parent_id, ids[f"{level}_id"])

    def create_item(item: Item, request: Request, conn=Depends(get_db)):
        parent_id = find_parent_id(conn, depth, path_ids(request))
        cursor = save(
            conn,
            f"INSERT INTO {level} (parent_id, name, description) VALUES (?, ?, ?)",
            (parent_id, item.name, item.description),
        )
        return fetch(conn, parent_id, cursor.lastrowid)

    def update_item(item: Item, request: Request, conn=Depends(get_db)):
        ids = path_ids(request)
        parent_id = find_parent_id(conn, depth, ids)
        item_id = fetch(conn, parent_id, ids[f"{level}_id"])["id"]
        save(
            conn,
            f"UPDATE {level} SET name = ?, description = ? WHERE id = ?",
            (item.name, item.description, item_id),
        )
        return fetch(conn, parent_id, item_id)

    def delete_item(request: Request, conn=Depends(get_db)):
        ids = path_ids(request)
        parent_id = find_parent_id(conn, depth, ids)
        item_id = fetch(conn, parent_id, ids[f"{level}_id"])["id"]
        save(conn, f"DELETE FROM {level} WHERE id = ?", (item_id,))
        return Response(status_code=204)

    routes = [
        (collection, "GET", list_items, 200),
        (collection, "POST", create_item, 201),
        (single, "GET", get_item, 200),
        (single, "PUT", update_item, 200),
        (single, "DELETE", delete_item, 204),
    ]
    for path, method, handler, status in routes:
        # The handlers read ids from the URL, so describe them for the /docs page.
        parameters = [
            {"name": f"{p}_id", "in": "path", "required": True, "schema": {"type": "integer"}}
            for p in LEVELS if f"{{{p}_id}}" in path
        ]
        app.add_api_route(
            path, handler, methods=[method], status_code=status, tags=[level],
            name=f"{handler.__name__}_{level}", openapi_extra={"parameters": parameters},
        )


for depth in range(len(LEVELS)):
    add_crud_routes(depth)


@app.get("/api/v1/sku", tags=["sku"])
def search_skus(location: str, department: str, category: str, subcategory: str,
                conn=Depends(get_db)):
    """Return the SKU rows that match the given meta-data (case-insensitive)."""
    rows = conn.execute(
        """SELECT * FROM sku
           WHERE location = ? AND department = ? AND category = ? AND subcategory = ?
           ORDER BY sku""",
        [value.strip() for value in (location, department, category, subcategory)],
    )
    return [dict(row) for row in rows]
