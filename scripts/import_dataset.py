"""python scripts/import_dataset.py <folder>
WARNING: MAP holds ASSUMED field names, not yet checked against the official dataset.
Edit the right-hand side to match its README. A wrong name stops the import."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))
from app.db import Base, Dish, Restaurant, Session, engine

MAP = {
    Restaurant: ("restaurants.json", {k: k for k in
        ["id", "name", "city", "cuisine", "rating", "is_open", "prep_minutes", "distance_km"]}),
    Dish: ("dishes.json", {k: k for k in
        ["id", "restaurant_id", "name", "price", "is_veg", "is_jain", "allergens"]}),
}

Base.metadata.create_all(engine)
with Session.begin() as s:
    for model, (file, fields) in MAP.items():
        rows = json.loads((Path(sys.argv[1]) / file).read_text(encoding="utf-8"))
        for row in rows:
            missing = [v for v in fields.values() if v not in row]
            if missing:
                sys.exit(f"{file}: missing {missing}. Actual fields: {list(row)}")
            s.merge(model(**{k: row[v] for k, v in fields.items()}))
        s.flush()
        print(f"{file}: {len(rows)} rows")
