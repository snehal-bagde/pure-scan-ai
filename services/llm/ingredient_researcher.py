import json
import structlog
import uuid
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from services.llm.model_router import ModelRouter
from services.llm.prompt_templates import build_ingredient_research_prompt
from data.models.ingredient import Ingredient
from data.models.ingredient_category_score import IngredientCategoryScore

logger = structlog.get_logger()

class IngredientResearcher:
    def __init__(self, session: AsyncSession):
        self._session = session
        self._router = ModelRouter()

    async def research_and_store(self, ingredient_name: str) -> Optional[Ingredient]:
        """Research an unknown ingredient using LLM and store it in DB."""
        logger.info("ingredient.research_start", name=ingredient_name)
        
        prompt = build_ingredient_research_prompt(ingredient_name)
        try:
            response_text = await self._router.generate(prompt, complexity="medium")
            # Try to parse JSON from response
            try:
                # Basic cleanup in case of markdown blocks
                if "```json" in response_text:
                    response_text = response_text.split("```json")[1].split("```")[0].strip()
                elif "```" in response_text:
                    parts = response_text.split("```")
                    if len(parts) >= 3:
                         response_text = parts[1].strip()
                    else:
                         response_text = parts[0].strip()
                
                data = json.loads(response_text)
            except Exception as e:
                logger.error("ingredient.research_json_error", error=str(e), text=response_text)
                return None

            # Create Ingredient record
            ing = Ingredient(
                id=uuid.uuid4(),
                name=data.get("name", ingredient_name),
                inci_name=data.get("inci_name"),
                description_simple=data.get("description_simple", "No description available."),
                aliases=[ingredient_name.lower()],
                is_confirmed=False
            )
            self._session.add(ing)
            await self._session.flush()

            severity = data.get("typical_severity", "safe")
            penalty = data.get("typical_penalty", 0.0)
            
            score = IngredientCategoryScore(
                id=uuid.uuid4(),
                ingredient_id=ing.id,
                category="cosmetic_leave_on",
                severity_level=severity,
                penalty_weight=penalty,
                exposure_type="leave_on",
                notes=data.get("category_notes")
            )
            self._session.add(score)
            
            score_wash = IngredientCategoryScore(
                id=uuid.uuid4(),
                ingredient_id=ing.id,
                category="cosmetic_wash_off",
                severity_level=severity,
                penalty_weight=max(0.0, float(penalty) - 1.0),
                exposure_type="wash_off"
            )
            self._session.add(score_wash)

            await self._session.commit()
            logger.info("ingredient.research_stored", name=ing.name, id=str(ing.id))
            return ing

        except Exception as e:
            logger.error("ingredient.research_failed", name=ingredient_name, error=str(e))
            return None
