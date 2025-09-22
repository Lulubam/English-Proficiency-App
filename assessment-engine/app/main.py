from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pathlib import Path
from typing import Optional
import json, random

import nltk
import language_tool_python
from sentence_transformers import SentenceTransformer, util
import textstat

app = FastAPI()

nltk.data.path.append('/app/nltk_data')

QUESTIONS_PATH = Path(__file__).parent / "questions.json"
tool = language_tool_python.LanguageTool('en-US')
model = SentenceTransformer('paraphrase-MiniLM-L6-v2')

def load_questions():
    with open(QUESTIONS_PATH) as f:
        return json.load(f)

class AssessmentRequest(BaseModel):
    action: str  # "get_prompt" or "submit_response"
    question_id: Optional[str] = None
    response_text: Optional[str] = None

@app.post("/assess")
async def handle_assessment(request: AssessmentRequest):
    questions = load_questions()

    if request.action == "get_prompt":
        question = random.choice(questions)
        output = {
            "action": "prompt",
            "question_id": question["id"],
            "prompt": question["prompt"],
            "level": question["level"],
            "type": question["type"]
        }
        if question["type"] == "reading":
            output["passage"] = question["passage"]
        return output

    elif request.action == "submit_response":
        if not request.question_id or not request.response_text:
            raise HTTPException(400, "Missing question_id or response_text")

        question = next((q for q in questions if q["id"] == request.question_id), None)
        if not question:
            raise HTTPException(404, "Question not found")

        text = request.response_text.strip()
        criteria = question["criteria"]
        weights = criteria["weights"]
        breakdown = {}
        feedback_messages = []

        # 1. Grammar
        matches = tool.check(text)
        breakdown["grammar"] = max(0, weights["grammar"] - len(matches))
        if len(matches) == 0:
            feedback_messages.append("✅ Excellent! No grammar mistakes found.")
        else:
            feedback_messages.append(
                f"⚠️ Found {len(matches)} grammar/spelling issues. "
                f"Example: '{matches[0].message}'"
            )

        # 2. Content similarity
        similarity = util.cos_sim(
            model.encode(text, convert_to_tensor=True),
            model.encode(question["model_answer"], convert_to_tensor=True)
        ).item()
        breakdown["content"] = round(similarity * weights["content"])
        if similarity > 0.8:
            feedback_messages.append("✅ Your response matches the key ideas very well.")
        elif similarity > 0.5:
            feedback_messages.append("⚠️ Your response covers some key ideas, but could be clearer or more complete.")
        else:
            feedback_messages.append("❌ Your response misses many important ideas. Try focusing more on the main points.")

        # 3. Vocabulary diversity
        words = [w.lower() for w in nltk.word_tokenize(text) if w.isalpha()]
        diversity = len(set(words)) / len(words) if words else 0
        breakdown["vocabulary"] = round(min(diversity * weights["vocabulary"], weights["vocabulary"]))
        if diversity > 0.5:
            feedback_messages.append("✅ Good use of varied vocabulary.")
        else:
            feedback_messages.append("⚠️ Try to use a wider range of words to make your answer more interesting.")

        # 4. Readability
        readability_score = textstat.flesch_reading_ease(text)
        breakdown["readability"] = max(0, weights["readability"] - abs(readability_score - 60) / 6)
        if readability_score > 70:
            feedback_messages.append("✅ Your writing is clear and easy to understand.")
        elif readability_score > 40:
            feedback_messages.append("⚠️ Your writing is understandable, but some sentences may be a bit complex.")
        else:
            feedback_messages.append("❌ Your writing is quite difficult to read. Try using shorter sentences and simpler words.")

        total_score = round(sum(breakdown.values()))

        return {
            "action": "result",
            "question_id": question["id"],
            "score": min(total_score, 100),
            "breakdown": breakdown,
            "feedback": feedback_messages
        }

    raise HTTPException(400, "Invalid action")
