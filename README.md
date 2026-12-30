# Meta-Data API

REST API for the Location > Department > Category > Subcategory hierarchy, with a SKU search.
Python, FastAPI and SQLite.

## Run

Needs Python 3.11 or newer. SQLite is built into Python, so there is no database server to install.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs to try every endpoint in the browser.

The first start creates `metadata.db` and loads the CSV files in `data/`.
Later starts keep your changes. To reset, stop the server and delete `metadata.db`.

## Test

```bash
pytest
```

## Endpoints

Each level has the same five operations.

| Level | Collection (GET, POST) | Single item (GET, PUT, DELETE) |
|---|---|---|
| Location | `/api/v1/location` | `/api/v1/location/{location_id}` |
| Department | `.../location/{location_id}/department` | `.../department/{department_id}` |
| Category | `.../department/{department_id}/category` | `.../category/{category_id}` |
| Subcategory | `.../category/{category_id}/subcategory` | `.../subcategory/{subcategory_id}` |

SKU search: `GET /api/v1/sku?location=&department=&category=&subcategory=`

```bash
# Sample search: returns SKUs 1 and 14
curl "http://127.0.0.1:8000/api/v1/sku?location=Perimeter&department=Bakery&category=Bakery%20Bread&subcategory=Bagels"

curl http://127.0.0.1:8000/api/v1/location/1/department

curl -X POST http://127.0.0.1:8000/api/v1/location \
  -H "Content-Type: application/json" \
  -d '{"name": "Outdoor", "description": "Garden area"}'
```

Status codes: 201 created, 204 deleted, 404 not found or wrong parent, 409 duplicate name, 422 invalid input.

## Design

- One table per level. Each row points to its parent, and deleting a parent deletes its children.
- Names are unique within a parent and compared without regard to case.
- The four levels behave the same, so one function (`add_crud_routes`) registers the routes for all of them.
- SKU rows store the meta-data names as text, so rows that do not match the hierarchy are still kept.
  Renaming or deleting meta-data does not change SKU rows.

## Data notes

The SKU data spells "Perimeter" as "Permiter". This is corrected while loading.
These other mismatches with the meta-data are kept as supplied:

| SKU | Value in SKU data | Meta-data |
|---|---|---|
| 4, 17 | Service Deli > All Other | Cheese All Other |
| 6 | Grocery > Crackers > Rice Cakes | not listed |
| 9 | Perimeter > GM > Housewares > Beeding | Center > GM > Housewares > Bedding |
| 13 | Other Seafood > Salads | Seafood Salads |

## Not included

Authentication and pagination.
