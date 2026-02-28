"""Claude AI integration for deal analysis and listing content generation."""
import json
import logging
from typing import Optional
import anthropic
from app.config import settings

logger = logging.getLogger(__name__)

_client: Optional[anthropic.Anthropic] = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    return _client


def analyze_deal(deal_data: dict) -> dict:
    """
    Analyze an arbitrage deal with Claude.
    Returns {score: int 0-100, analysis: str, risks: list[str]}
    """
    prompt = f"""You are an expert Amazon FBA seller and retail arbitrage specialist.
Analyze this potential retail arbitrage deal and provide a score and brief analysis.

Product: {deal_data.get('product_name', 'Unknown')}
Category: {deal_data.get('category', 'Unknown')}
Buy Price (retail clearance): ${deal_data.get('retailer_sale_price', 0):.2f}
Original Price: ${deal_data.get('retailer_original_price') or 'N/A'}
Amazon Current Price: ${deal_data.get('amazon_current_price') or 'N/A'}
Estimated Margin: {deal_data.get('margin_pct', 0) * 100:.1f}%
Amazon Sales Rank: {deal_data.get('amazon_sales_rank') or 'N/A'}
Amazon Reviews: {deal_data.get('amazon_review_count') or 'N/A'} ({deal_data.get('amazon_rating') or 'N/A'} stars)
Number of Amazon Sellers: {deal_data.get('amazon_num_sellers') or 'N/A'}

Evaluate:
1. Is the margin viable after all Amazon FBA fees?
2. Competition level (too many sellers?)
3. Sales velocity risk (will it sell quickly enough?)
4. Any IP/brand restriction risks?
5. Seasonality concerns?

Return ONLY a valid JSON object:
{{
  "score": <integer 0-100>,
  "analysis": "<2-3 sentence summary of why this is or isn't a good deal>",
  "risks": ["<risk 1>", "<risk 2>"]
}}"""

    try:
        client = _get_client()
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        text = message.content[0].text.strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        result = json.loads(text)
        return {
            "score": int(result.get("score", 50)),
            "analysis": str(result.get("analysis", "")),
            "risks": result.get("risks", []),
        }
    except json.JSONDecodeError:
        logger.warning("Claude returned non-JSON for deal analysis")
        return {"score": 50, "analysis": "Analysis unavailable.", "risks": []}
    except Exception as e:
        logger.error("Claude deal analysis failed: %s", e)
        return {"score": 50, "analysis": "Analysis unavailable.", "risks": []}


def generate_listing_content(product_info: dict) -> dict:
    """
    Generate Amazon listing content (title, bullet points, description, keywords).
    product_info: {asin, title, category, brand, features, price}
    Returns {title, bullet_points: list[str], description, keywords: list[str]}
    """
    prompt = f"""You are an expert Amazon copywriter. Create optimized Amazon listing content.

Product ASIN: {product_info.get('asin', '')}
Product Title (current): {product_info.get('title', '')}
Brand: {product_info.get('brand', 'Unknown')}
Category: {product_info.get('category', 'Unknown')}
Price: ${product_info.get('price', 0):.2f}
Condition: {product_info.get('condition', 'New')}
Known Features: {product_info.get('features', 'N/A')}

Create an optimized Amazon listing:
- Title: SEO-optimized, max 200 chars, include brand + key features + use case
- Bullet points: exactly 5 bullets, each starting with a CAPITALIZED feature name, max 255 chars each
- Description: 2-3 sentences, benefit-focused, max 2000 chars
- Keywords: 8-10 backend search keywords (do NOT repeat words from title)

Return ONLY a valid JSON object:
{{
  "title": "<optimized title>",
  "bullet_points": ["<bullet 1>", "<bullet 2>", "<bullet 3>", "<bullet 4>", "<bullet 5>"],
  "description": "<product description>",
  "keywords": ["keyword1", "keyword2", ...]
}}"""

    try:
        client = _get_client()
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )
        text = message.content[0].text.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        result = json.loads(text)
        return {
            "title": str(result.get("title", "")),
            "bullet_points": result.get("bullet_points", []),
            "description": str(result.get("description", "")),
            "keywords": result.get("keywords", []),
        }
    except json.JSONDecodeError:
        logger.warning("Claude returned non-JSON for listing content")
        return {"title": "", "bullet_points": [], "description": "", "keywords": []}
    except Exception as e:
        logger.error("Claude listing content generation failed: %s", e)
        return {"title": "", "bullet_points": [], "description": "", "keywords": []}
