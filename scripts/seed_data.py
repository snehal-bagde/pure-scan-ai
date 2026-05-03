"""Run once to seed the database with sample ingredients and products.

Usage:
    python scripts/seed_data.py
"""
import asyncio
import uuid

from sqlalchemy import text

from data.models.base import async_session_factory, engine, Base
from data.models.ingredient import Ingredient
from data.models.ingredient_category_score import IngredientCategoryScore
from data.models.product import Product
from data.models.product_ingredient import ProductIngredient

# ─── Ingredient definitions ───────────────────────────────────────────────────

INGREDIENTS = [
    {
        "name": "Oxybenzone",
        "inci_name": "Benzophenone-3",
        "description_simple": "A UV filter used in sunscreens. Linked to hormone disruption and coral reef damage.",
        "aliases": ["Benzophenone-3", "oxybenzon"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "severe",
                "penalty_weight": 4.0,
                "exposure_type": "leave_on",
                "notes": "Endocrine disruptor; banned in some regions.",
            }
        ],
    },
    {
        "name": "Glycerin",
        "inci_name": "Glycerin",
        "description_simple": "A powerful humectant that draws moisture into the skin, keeping it hydrated and soft.",
        "aliases": ["glycerine"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "3-O-Ethyl Ascorbic Acid",
        "inci_name": "3-O-Ethyl Ascorbic Acid",
        "description_simple": "A stable Vitamin C derivative that brightens skin tone and provides antioxidant protection.",
        "aliases": ["3-0-ethy ascorbic aci", "ethyl ascorbic acid", "vitamin c"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Centella Asiatica Leaf Water",
        "inci_name": "Centella Asiatica Leaf Water",
        "description_simple": "Known for its incredible soothing and anti-inflammatory properties; helps repair the skin barrier.",
        "aliases": ["itt cet asiatic leat water", "centella leaf water"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Sodium Hyaluronate",
        "inci_name": "Sodium Hyaluronate",
        "description_simple": "A form of hyaluronic acid that penetrates deep into the skin to provide intense hydration.",
        "aliases": ["sodium han", "fn hyaluronate"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Phenoxyethanol",
        "inci_name": "Phenoxyethanol",
        "description_simple": "A safe preservative used to prevent microbial growth and ensure product shelf life.",
        "aliases": ["phenoxyethano"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Ethylhexylglycerin",
        "inci_name": "Ethylhexylglycerin",
        "description_simple": "A skin-conditioning agent and preservative booster that helps keep skin soft.",
        "aliases": ["ethylhexyiglycerin"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Acetyl Glucosamine",
        "inci_name": "Acetyl Glucosamine",
        "description_simple": "A skin-replenishing ingredient that helps reduce signs of aging and brightens the complexion.",
        "aliases": ["acety bosamine", "glucosamine"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Ethoxydiglycol",
        "inci_name": "Ethoxydiglycol",
        "description_simple": "A solvent that improves the efficacy of active ingredients like Vitamin C.",
        "aliases": ["etarysycol"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Pullulan",
        "inci_name": "Pullulan",
        "description_simple": "A natural film-forming agent that provides an instant skin-tightening effect.",
        "aliases": ["pullulan"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Xanthan Gum",
        "inci_name": "Xanthan Gum",
        "description_simple": "A natural thickener and stabilizer that gives the serum its smooth texture.",
        "aliases": ["xanthan lor", "xan"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Sclerotium Gum",
        "inci_name": "Sclerotium Gum",
        "description_simple": "A natural gelling agent with skin-smoothing and softening properties.",
        "aliases": ["stetum gum", "sclerotium"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Lecithin",
        "inci_name": "Lecithin",
        "description_simple": "A natural emollient that helps hydrate and restore the skin's moisture barrier.",
        "aliases": ["lecithin"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Lactic Acid",
        "inci_name": "Lactic Acid",
        "description_simple": "A gentle AHA that exfoliates the skin, improves texture, and boosts hydration.",
        "aliases": ["lacic acd"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Hydroxyethylcellulose",
        "inci_name": "Hydroxyethylcellulose",
        "description_simple": "A plant-derived thickening agent that helps improve the consistency of the product.",
        "aliases": ["hydroxyethyicellulose"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Sodium Gluconate",
        "inci_name": "Sodium Gluconate",
        "description_simple": "A chelating agent that helps stabilize the product and soften the water.",
        "aliases": ["sodium gluconat"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
    {
        "name": "Dimethyl Isosorbide",
        "inci_name": "Dimethyl Isosorbide",
        "description_simple": "A high-purity solvent that helps active ingredients penetrate the skin more effectively.",
        "aliases": ["dimethyl isosorbide"],
        "scores": [
            {
                "category": "cosmetic_leave_on",
                "severity_level": "safe",
                "penalty_weight": 0.0,
                "exposure_type": "leave_on",
            }
        ],
    },
]

# ─── Product definitions ───────────────────────────────────────────────────────
# Each ingredient entry: (ingredient_name, position, concentration_or_None)

PRODUCTS = [
    {
        "name": "SunShield SPF50",
        "brand": "PureLab",
        "category": "cosmetic_leave_on",
        "barcode": "TEST-001",
        "ingredients": [
            ("Oxybenzone", 1, 0.06),
            ("Titanium Dioxide", 2, 0.10),
            ("Fragrance", 3, None),
        ],
    },
    {
        "name": "FoamyFresh Face Wash",
        "brand": "CleanCo",
        "category": "cosmetic_wash_off",
        "barcode": "TEST-002",
        "ingredients": [
            ("Sodium Lauryl Sulfate", 1, 0.15),
            ("Fragrance", 2, None),
        ],
    },
    {
        "name": "LightBite Protein Bar",
        "brand": "NutriSnap",
        "category": "food",
        "barcode": "TEST-003",
        "ingredients": [
            ("Aspartame", 1, 0.005),
            ("Titanium Dioxide", 2, None),
        ],
    },
]


async def seed():
    async with async_session_factory() as session:
        # Check if already seeded
        result = await session.execute(text("SELECT COUNT(*) FROM ingredients"))
        count = result.scalar()
        if count and count > 0:
            print(f"Already seeded ({count} ingredients found). Skipping.")
            return

        # ── Seed ingredients ──────────────────────────────────────────────────
        ing_map: dict[str, uuid.UUID] = {}
        for data in INGREDIENTS:
            ing = Ingredient(
                id=uuid.uuid4(),
                name=data["name"],
                inci_name=data.get("inci_name"),
                description_simple=data["description_simple"],
                aliases=data.get("aliases", []),
            )
            session.add(ing)
            await session.flush()
            ing_map[data["name"]] = ing.id

            for s in data.get("scores", []):
                score = IngredientCategoryScore(
                    id=uuid.uuid4(),
                    ingredient_id=ing.id,
                    category=s["category"],
                    severity_level=s["severity_level"],
                    penalty_weight=s["penalty_weight"],
                    exposure_type=s["exposure_type"],
                    safe_limit=s.get("safe_limit"),
                    notes=s.get("notes"),
                )
                session.add(score)

        await session.flush()
        print(f"Seeded {len(INGREDIENTS)} ingredients.")

        # ── Seed products ─────────────────────────────────────────────────────
        for pdata in PRODUCTS:
            product = Product(
                id=uuid.uuid4(),
                name=pdata["name"],
                brand=pdata["brand"],
                category=pdata["category"],
                barcode=pdata["barcode"],
            )
            session.add(product)
            await session.flush()

            for ing_name, position, concentration in pdata["ingredients"]:
                if ing_name not in ing_map:
                    print(f"  WARNING: ingredient '{ing_name}' not in map, skipping.")
                    continue
                pi = ProductIngredient(
                    id=uuid.uuid4(),
                    product_id=product.id,
                    ingredient_id=ing_map[ing_name],
                    position=position,
                    concentration=concentration,
                )
                session.add(pi)

        await session.commit()
        print(f"Seeded {len(PRODUCTS)} products.")
        print("Seed complete ✓")


if __name__ == "__main__":
    asyncio.run(seed())
