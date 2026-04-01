from __future__ import annotations

from fastapi import FastAPI

from apps.api.data import (
    DEFAULT_DATABASE_PATH,
    CardDatabase,
    WebCardCatalogResponse,
    get_web_card_catalog,
)


def create_app(database: CardDatabase | None = None) -> FastAPI:
    app = FastAPI(title="eki-database api")

    @app.get("/api/healthz")
    def healthz() -> dict[str, str]:
        return {
            "status": "ok",
            "databasePath": str(database.db_path if database is not None else DEFAULT_DATABASE_PATH),
        }

    @app.get("/api/cards/catalog")
    def web_card_catalog() -> dict[str, object]:
        catalog = (
            database.get_web_card_catalog()
            if database is not None
            else get_web_card_catalog()
        )
        return _serialize_web_card_catalog(catalog)

    return app


def _serialize_web_card_catalog(
    catalog: WebCardCatalogResponse,
) -> dict[str, object]:
    # HTTP 响应用 camelCase，避免前端再做一层字段名转换。
    return {
        "items": [
            {
                "cardCode": item.card_code,
                "name": item.name,
                "faction": item.faction,
                "period": item.period,
                "cardType": item.card_type,
                "rarity": item.rarity,
                "unitType": item.unit_type,
                "costValue": item.cost_value,
                "costLabel": item.cost_label,
                "strength": item.strength,
                "intelligence": item.intelligence,
                "skillTags": list(item.skill_tags),
                "stratName": item.strat_name,
                "stratCaption": item.strat_caption,
                "flavorText": item.flavor_text,
                "imageUrl": item.image_url,
                "wikiUrl": item.wiki_url,
                "officialUrl": item.official_url,
                "updatedAt": item.updated_at,
            }
            for item in catalog.items
        ],
        "facets": {
            "factions": list(catalog.facets.factions),
            "unitTypes": list(catalog.facets.unit_types),
            "costRange": list(catalog.facets.cost_range),
            "strengthRange": list(catalog.facets.strength_range),
            "intelligenceRange": list(catalog.facets.intelligence_range),
            "total": catalog.facets.total,
        },
    }


app = create_app()
