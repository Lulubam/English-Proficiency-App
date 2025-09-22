from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import os
import httpx
from statistics import mean
import json
import asyncio
import re
from typing import AsyncGenerator
import re
from json import JSONDecodeError


# ---- Config ----
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
MODEL_NAME = os.getenv("OPENROUTER_MODEL", "mistralai/mistral-7b-instruct")

app = FastAPI(title="Learning Pathway Generator")

# ---- Request/Response Models ----
class AssessmentBreakdown(BaseModel):
    grammar: Optional[float] = 0
    content: Optional[float] = 0
    vocabulary: Optional[float] = 0
    readability: Optional[float] = 0

class AssessmentRecord(BaseModel):
    question_id: str
    type: str   #reading,writing
    level: str #advanced,intermidate
    score: int
    breakdown: AssessmentBreakdown
    feedback: List[str] = Field(default_factory=list)
    created_at: Optional[str] = None

class GenerateRequest(BaseModel):
    user_id: int
    username: Optional[str] = None
    assessments: List[AssessmentRecord]

class GenerateResponse(BaseModel):
    plan: Dict[str, Any]
    model: str

# ---- Helpers ----
def summarize_assessments(assessments: List[AssessmentRecord]) -> Dict[str, Any]:
    total = len(assessments)
    by_type = {"writing": [], "reading": []}
    for a in assessments:
        by_type.setdefault(a.type, []).append(a.score)

    def avg_cat(cat: str) -> float:
        vals = [getattr(a.breakdown, cat) or 0 for a in assessments]
        # FIX: Ensure no negative values and clamp between 0-100
        valid_vals = [max(0, min(100, v)) for v in vals if v is not None]
        return round(mean(valid_vals), 1) if valid_vals else 0.0

    category_avgs = {
        "grammar": avg_cat("grammar"),
        "content": avg_cat("content"),
        "vocabulary": avg_cat("vocabulary"),
        "readability": avg_cat("readability"),
    }

    level_counts: Dict[str, int] = {}
    for a in assessments:
        level_counts[a.level] = level_counts.get(a.level, 0) + 1

    strengths = sorted(category_avgs.items(), key=lambda kv: kv[1], reverse=True)[:2]
    needs = sorted(category_avgs.items(), key=lambda kv: kv[1])[:2]

    recent = assessments[-5:] if total >= 5 else assessments
    recent_scores = [max(0, min(100, a.score)) for a in recent]  # FIX: Clamp scores
    recent_avg = round(mean(recent_scores), 1) if recent_scores else 0

    return {
        "total_attempts": total,
        "avg_score_all": round(mean([max(0, min(100, a.score)) for a in assessments]), 1) if assessments else 0,  # FIX
        "avg_score_writing": round(mean([max(0, min(100, s)) for s in by_type["writing"]]), 1) if by_type["writing"] else 0,  # FIX
        "avg_score_reading": round(mean([max(0, min(100, s)) for s in by_type["reading"]]), 1) if by_type["reading"] else 0,  # FIX
        "category_averages": category_avgs,
        "level_counts": level_counts,
        "recent_avg_score": recent_avg,
        "strengths": [k for k, _ in strengths],
        "areas_for_improvement": [k for k, _ in needs],
    }

def build_prompt(username: Optional[str], summary: Dict[str, Any], assessments: List[AssessmentRecord]) -> List[Dict[str, str]]:
    sample_feedback = []
    for a in assessments[-6:]:
        sample_feedback.extend(a.feedback[:1])
    sample_feedback = sample_feedback[:6]

    system = {
        "role": "system",
        "content": (
            "You are an expert ESL curriculum designer. Create a practical, compact 4-week study plan "
            "for a learner based on their recent graded assessments. Balance reading and writing each week. "
            "Use clear, student-friendly language and measurable goals. Include short daily tasks (Mon–Fri). "
            "Reference common, freely available resources (e.g., news articles, public-domain texts) generically."
        )
    }

    user = {
        "role": "user",
        "content": f"""
Learner: {username or 'Student'}
Summary:
- Total attempts: {summary['total_attempts']}
- Average score (all): {summary['avg_score_all']}
- Average score (writing): {summary['avg_score_writing']}
- Average score (reading): {summary['avg_score_reading']}
- Category averages: {summary['category_averages']}
- Strengths: {summary['strengths']}
- Areas for improvement: {summary['areas_for_improvement']}
- Recent average (last attempts): {summary['recent_avg_score']}

Recent feedback samples:
{chr(10).join(f"- {line}" for line in sample_feedback) if sample_feedback else "- (no feedback available)"}

Requirements:
- Output JSON ONLY with this exact top-level shape (no prose):
{{
  "weeks": [
    {{"title": "Week 1: ...","focus": ["reading","writing"],"objectives":["..."],"daily_plan":{{"Mon":["..."],"Tue":["..."],"Wed":["..."],"Thu":["..."],"Fri":["..."]}},"assessments":["..."],"tips":["..."]}},
    ... (Weeks 2-4)
  ],
  "overall_recommendations": ["..."],
  "estimated_level": "beginner|intermediate|advanced",
  "success_metrics": ["..."]
}}
- Keep tasks short and specific (10–30 minutes).
- Tie practice to the learner's weakest categories.
- Include at least one timed writing each week and one reading summary task.
- Avoid external links; name resource types instead.
"""
    }
    return [system, user]

#call
async def call_openrouter(messages, request):
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY is not set")

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": f"{request.base_url}",
        "X-Title": "English Masterclass App"
    }

    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.4,
        "max_tokens": 2000  # Limit response size
    }

    print("\n--- OpenRouter Request Payload ---")
    print(payload)

    async with httpx.AsyncClient() as client:
        try:
            res = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                json=payload,
                headers=headers,
                timeout=120.0  # Simple timeout value, not complex object
            )
            res.raise_for_status()
            response_data = res.json()
            
            print("\n--- OpenRouter Raw Response ---")
            print(response_data)
            
            return response_data
            
        except httpx.HTTPStatusError as e:
            raise HTTPException(
                status_code=e.response.status_code,
                detail=f"OpenRouter HTTP error: {e.response.text}"
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"OpenRouter error: {str(e)}")

def parse_llm_response(llm_content: str) -> Dict[str, Any]:
    """Robust JSON parsing that handles common LLM formatting issues"""
    
    # Try multiple extraction methods
    extraction_methods = [
        # Method 1: Extract from code blocks
        lambda: re.search(r'```(?:json)?\s*(\{[\s\S]*\})\s*```', llm_content),
        # Method 2: Find any JSON object
        lambda: re.search(r'\{[\s\S]*\}', llm_content),
        # Method 3: Find the first brace to last brace
        lambda: re.search(r'\{.*\}', llm_content, re.DOTALL)
    ]
    
    json_str = None
    for method in extraction_methods:
        match = method()
        if match:
            json_str = match.group(1) if match.groups() else match.group(0)
            break
    
    if not json_str:
        raise HTTPException(status_code=500, detail="No JSON found in LLM response")
    
    # Try to parse directly first
    try:
        return json.loads(json_str)
    except JSONDecodeError as e:
        # If direct parsing fails, try to fix common issues
        fixed_json = fix_json_issues(json_str)
        try:
            return json.loads(fixed_json)
        except JSONDecodeError:
            # If still failing, provide a fallback response
            return create_fallback_plan()
    
def fix_json_issues(json_str: str) -> str:
    """Fix common JSON issues from LLM responses"""
    # 1. Remove trailing commas in arrays and objects
    json_str = re.sub(r',\s*([}\]])', r'\1', json_str)
    
    # 2. Fix missing quotes around property names (rare but possible)
    json_str = re.sub(r'(\{|\,)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*:', r'\1"\2":', json_str)
    
    # 3. Fix single quotes to double quotes
    json_str = re.sub(r"'([^']*)'", r'"\1"', json_str)
    
    # 4. Escape problematic characters
    json_str = json_str.replace('\\', '\\\\')
    
    return json_str

def create_fallback_plan() -> Dict[str, Any]:
    #fallback 
    return {
        "weeks": [
            {
                "title": "Week 1: Foundation Building",
                "focus": ["writing", "grammar"],
                "objectives": ["Improve basic writing skills", "Build vocabulary foundation"],
                "daily_plan": {
                    "Mon": ["15 min grammar exercises", "10 new vocabulary words"],
                    "Tue": ["Write 5 simple sentences", "Review vocabulary"],
                    "Wed": ["15 min reading practice,", "Grammar quiz"],
                    "Thu": ["Write a short paragraph", "Vocabulary review"],
                    "Fri": ["Timed writing exercise", "Weekly review"]
                },
                "assessments": ["Paragraph writing", "Grammar test"],
                "tips": ["Focus on one concept at a time", "Practice daily"]
            }
        ],
        "overall_recommendations": [
            "Practice consistently every day",
            "Focus on your weakest areas first",
            "Use a variety of learning resources"
        ],
        "estimated_level": "beginner",
        "success_metrics": [
            "Improved grammar accuracy",
            "Increased vocabulary usage",
            "Better writing fluency"
        ]
    }

#glp
@app.post("/generate-learning-pathway", response_model=GenerateResponse)
async def generate_learning_pathway(req: GenerateRequest, request: Request):
    if len(req.assessments) < 15:
        raise HTTPException(status_code=400, detail="Need at least 15 assessment results to generate a pathway.")
    
    summary = summarize_assessments(req.assessments)
    messages = build_prompt(req.username, summary, req.assessments)
    
    try:
        # Get response from OpenRouter
        openrouter_response = await call_openrouter(messages, request)
        llm_content = openrouter_response['choices'][0]['message']['content']
        
        # Use robust JSON parsing
        parsed_plan = parse_llm_response(llm_content)
        
        return GenerateResponse(plan=parsed_plan, model=MODEL_NAME)
        
    except Exception as e:
        # If everything fails, return a fallback plan
        fallback_plan = create_fallback_plan()
        return GenerateResponse(plan=fallback_plan, model="fallback")