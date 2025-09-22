from fastapi import FastAPI, HTTPException, status, Depends
from pydantic import BaseModel
import databases
import sqlalchemy
import os
import time 
import httpx
from typing import List, Optional
from sqlalchemy.dialects.postgresql import JSONB
from fastapi import APIRouter
from fastapi import FastAPI, Request
import json
from fastapi.responses import StreamingResponse
import httpx


# Environment variables from Docker
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_USER = os.getenv("DB_USER", "myuser")
DB_PASSWORD = os.getenv("DB_PASSWORD", "mypass")
DB_NAME = os.getenv("DB_NAME", "authdb")

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Database setup 
database = databases.Database(DATABASE_URL)
metadata = sqlalchemy.MetaData()

users = sqlalchemy.Table(
    "users",
    metadata,
    sqlalchemy.Column("id", sqlalchemy.Integer, primary_key=True),
    sqlalchemy.Column("username", sqlalchemy.String, unique=True),
    sqlalchemy.Column("password", sqlalchemy.String),
)

assessments = sqlalchemy.Table(
    "assessments",
    metadata,
    sqlalchemy.Column("id", sqlalchemy.Integer, primary_key=True),
    sqlalchemy.Column("user_id", sqlalchemy.Integer, sqlalchemy.ForeignKey("users.id")),
    sqlalchemy.Column("question_id", sqlalchemy.String, nullable=False),
    sqlalchemy.Column("score", sqlalchemy.Integer, nullable=False),
    sqlalchemy.Column("breakdown", sqlalchemy.JSON),
    sqlalchemy.Column("feedback", sqlalchemy.JSON),
    sqlalchemy.Column("created_at", sqlalchemy.DateTime, server_default=sqlalchemy.func.now())
)

learning_paths = sqlalchemy.Table(
    "learning_paths",
    metadata,
    sqlalchemy.Column("id", sqlalchemy.Integer, primary_key=True),
    sqlalchemy.Column("user_id", sqlalchemy.Integer, sqlalchemy.ForeignKey("users.id")),
    sqlalchemy.Column("plan", JSONB, nullable=False),
    sqlalchemy.Column("model", sqlalchemy.String(120), nullable=False),
    sqlalchemy.Column("created_at", sqlalchemy.DateTime, server_default=sqlalchemy.func.now())
)

questions_table = sqlalchemy.Table(
    "questions",
    metadata,
    sqlalchemy.Column("id", sqlalchemy.String(10), primary_key=True),
    sqlalchemy.Column("type", sqlalchemy.String(20), nullable=False),
    sqlalchemy.Column("prompt", sqlalchemy.Text, nullable=False),
    sqlalchemy.Column("passage", sqlalchemy.Text, nullable=True),
    sqlalchemy.Column("level", sqlalchemy.String(20), nullable=False),
    sqlalchemy.Column("model_answer", sqlalchemy.Text, nullable=False),
    sqlalchemy.Column("min_words", sqlalchemy.Integer, nullable=False),
    sqlalchemy.Column("max_words", sqlalchemy.Integer, nullable=False),
    sqlalchemy.Column("grammar_weight", sqlalchemy.Integer, nullable=False),
    sqlalchemy.Column("content_weight", sqlalchemy.Integer, nullable=False),
    sqlalchemy.Column("vocabulary_weight", sqlalchemy.Integer, nullable=False),
    sqlalchemy.Column("readability_weight", sqlalchemy.Integer, nullable=False),
    sqlalchemy.Column("created_at", sqlalchemy.DateTime, server_default=sqlalchemy.func.now()),
    sqlalchemy.Column("updated_at", sqlalchemy.DateTime, server_default=sqlalchemy.func.now(), onupdate=sqlalchemy.func.now())
)

engine = sqlalchemy.create_engine(DATABASE_URL)

for _ in range(90):
    try:
        with engine.connect() as conn:
            print("Database connected")
        break
    except Exception:
        print("Waiting for database to be ready...")
        time.sleep(2)

metadata.create_all(engine)  

app = FastAPI(title="Auth API")

# Models
class UserIn(BaseModel):
    username: str
    password: str

class UserOut(BaseModel):
    id: int
    username: str

class ResponseMsg(BaseModel):
    success: bool
    message: str

class WritingAssessmentRequest(BaseModel):
    action: str
    username: str
    question_id: Optional[str] = None
    response_text: Optional[str] = None


class PathwayRequest(BaseModel):
    username: str

class QuestionIn(BaseModel):
    id: str
    type: str  # 'writing' or 'reading'
    prompt: str
    passage: Optional[str] = None
    level: str  # 'beginner', 'intermediate', or 'advanced'
    model_answer: str
    min_words: int
    max_words: int
    grammar_weight: int
    content_weight: int
    vocabulary_weight: int
    readability_weight: int
    
@app.on_event("startup")
async def startup():
    await database.connect()

@app.on_event("shutdown")
async def shutdown():
    await database.disconnect()

# Register endpoint
@app.post("/register", response_model=ResponseMsg, status_code=status.HTTP_201_CREATED)
async def register(user: UserIn):
    query = users.select().where(users.c.username == user.username)
    existing = await database.fetch_one(query)

    if existing:
        raise HTTPException(status_code=400, detail="Username already exists.")

    query = users.insert().values(username=user.username, password=user.password)
    await database.execute(query)
    return {"success": True, "message": f"User '{user.username}' registered."}

# Login endpoint
@app.post("/login", response_model=ResponseMsg)
async def login(user: UserIn):
    query = users.select().where(
        (users.c.username == user.username) & (users.c.password == user.password)
    )
    existing = await database.fetch_one(query)

    if not existing:
        raise HTTPException(status_code=401, detail="Invalid credentials.")

    return {"success": True, "message": f"Logged in as '{user.username}'."}

# Admin endpoint - list users
@app.get("/users", response_model=list[UserOut])
async def list_users():
    query = users.select()
    rows = await database.fetch_all(query)
    return [{"id": row["id"], "username": row["username"]} for row in rows]

# Base URL of your GPT adapter
OPENROUTER_ADAPTER_URL = "http://gpt-adapter:9000"

@app.post("/chat-stream")
async def chat_stream_proxy(request: Request):
   
    #Streaming proxy endpoint.
    #Forwards incoming JSON to gpt-adapter /chat-stream and streams the response back.

    # Read incoming JSON from the client
    data = await request.json()

    async def event_stream():
        # Create async client for streaming
        async with httpx.AsyncClient(timeout=None) as client:
            # Forward POST request to gpt-adapter /chat-stream
            async with client.stream(
                "POST",
                f"{OPENROUTER_ADAPTER_URL}/chat-stream",
                json=data,
            ) as response:
                # Stream each line as it arrives
                async for line in response.aiter_lines():
                    if line:
                        yield line + "\n"

    # Return streaming response to the client
    return StreamingResponse(event_stream(), media_type="text/event-stream")

#assessment engine 
@app.post("/writing-assessment", response_model=dict)
async def writing_assessment_proxy(request: WritingAssessmentRequest):
    username = request.username
    try:
        async with httpx.AsyncClient() as client:
            # Forward request to assessment engine
            assessment_url = "http://assessment-engine:8000/assess"
            res = await client.post(assessment_url, json=request.dict(), timeout=30.0)
            result = res.json()

            # Only store if it's a completed assessment result
            if result.get("action") == "result":
                # find the user
                query = users.select().where(users.c.username == username)
                user = await database.fetch_one(query)
                if not user:
                    raise HTTPException(status_code=404, detail="User not found")

                # insert into DB
                insert_query = assessments.insert().values(
                    user_id=user["id"],
                    question_id=result["question_id"],
                    score=result["score"],
                    breakdown=result.get("breakdown"),
                    feedback=result.get("feedback")
                )
                await database.execute(insert_query)

            return result

    except httpx.ConnectError:
        raise HTTPException(
            status_code=502,
            detail="Assessment service unavailable"
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Assessment service timeout"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error communicating with assessment service: {str(e)}"
        )

#fetch users
async def fetch_user_assessments(user_id: int, database, limit: int = 50):
    query = """
        SELECT question_id, score, breakdown, feedback, created_at
        FROM assessments
        WHERE user_id = :uid
        ORDER BY created_at ASC
        LIMIT :lim
    """
    rows = await database.fetch_all(query=query, values={"uid": user_id, "lim": limit})
    return rows


def safe_json_parse(value, fallback):
    if not value:
        return fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except Exception:
        return fallback



#glp
@app.post("/generate-learning-pathway")
async def generate_learning_pathway(req: PathwayRequest, request: Request = None):
    # Find user
    q_user = users.select().where(users.c.username == req.username)
    user = await database.fetch_one(q_user)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user_id = user["id"]

    # Count assessments
    count_q = "SELECT COUNT(*) FROM assessments WHERE user_id = :uid"
    total = await database.fetch_val(query=count_q, values={"uid": user_id})
    if total < 15:
        raise HTTPException(status_code=400, detail="User must complete at least 15 assessments.")

    # Pull up to last 50 assessments to give the model context
    rows = await fetch_user_assessments(user_id, database, limit=50)

    # We also need type & level for each question. If not stored, you can map them
    # by reloading questions.json in the aggregator or in the generator.
    # Simplest: add `type` & `level` columns to assessments table going forward.
    # For now, try to infer via questions.json loaded here:
    try:
        import json
        from pathlib import Path
        QUESTIONS_PATH = Path("/app/questions.json")  # mount this file or adjust path
        with open(QUESTIONS_PATH, "r") as f:
            questions = {q["id"]: q for q in json.load(f)}
    except Exception:
        questions = {}

    # Shape payload for generator
    shaped = []
    for r in rows:
        qid = r["question_id"]
        qmeta = questions.get(qid, {})
        shaped.append({
            "question_id": qid,
            "type": qmeta.get("type", "writing"),
            "level": qmeta.get("level", "intermediate"),
            "score": r["score"],
            "breakdown": safe_json_parse(r["breakdown"], {}),  
            "feedback": safe_json_parse(r["feedback"], []),   
            "created_at": r["created_at"].isoformat() if r["created_at"] else None
        })

    payload = {
        "user_id": user_id,
        "username": req.username,
        "assessments": shaped
    }

    # Call the learning-pathway-service
    generator_url = os.getenv("LEARNING_PATHWAY_URL", "http://learning-pathway-generator:8000/generate-learning-pathway")

    try:
        # Use simple timeout value instead of complex timeout object
        async with httpx.AsyncClient() as client:
            res = await client.post(generator_url, json=payload, timeout=120.0)
            res.raise_for_status()
            data = res.json()
            
            # Validate the response structure
            if "plan" not in data:
                raise HTTPException(status_code=500, detail="Invalid response from pathway generator: missing 'plan' field")
            
            # persist plan
            ins = learning_paths.insert().values(
                user_id=user_id,
                plan=data["plan"],
                model=data.get("model", "unknown")
            )
            await database.execute(ins)

            return data
            
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Pathway generation service timeout")
    except httpx.ConnectError:
        raise HTTPException(status_code=502, detail="Cannot connect to pathway generation service")
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code, 
            detail=f"Pathway generator error: {e.response.text}"
        )
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="Invalid JSON response from pathway generator")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")
    
#WEBSITE ENDPOINTS
# Admin endpoint - list users
@app.get("/users", response_model=list[UserOut])
async def list_users():
    query = users.select()
    rows = await database.fetch_all(query)
    return [{"id": row["id"], "username": row["username"]} for row in rows]


@app.get("/admin/user/{user_id}/assessments")
async def get_user_assessments(user_id: int, limit: int = 50):
    #Get a user's assessment history
    query = assessments.select().where(assessments.c.user_id == user_id).order_by(assessments.c.created_at.desc()).limit(limit)
    rows = await database.fetch_all(query)
    return [
        {
            "question_id": row["question_id"],
            "score": row["score"],
            "breakdown": row["breakdown"],
            "feedback": row["feedback"],
            "created_at": row["created_at"].isoformat() if row["created_at"] else None
        }
        for row in rows
    ]

@app.get("/admin/user/{user_id}/pathways")
async def get_user_pathways(user_id: int):
    #Get all learning pathways for a user
    query = learning_paths.select().where(learning_paths.c.user_id == user_id).order_by(learning_paths.c.created_at.desc())
    rows = await database.fetch_all(query)
    return [
        {
            "id": row["id"],
            "plan": row["plan"],
            "model": row["model"],
            "created_at": row["created_at"].isoformat() if row["created_at"] else None
        }
        for row in rows
    ]

@app.get("/admin/user/{user_id}/stats")
async def get_user_stats(user_id: int):
    # Get stats
    query = assessments.select().where(assessments.c.user_id == user_id)
    rows = await database.fetch_all(query)
    
    if not rows:
        return {"error": "No assessments found"}
    
    scores = [row["score"] for row in rows]
    latest_assessment = max(rows, key=lambda x: x["created_at"])
    
    return {
        "total_assessments": len(rows),
        "average_score": sum(scores) / len(scores),
        "latest_score": latest_assessment["score"],
        "score_trend": scores[-10:],  # Last 10 scores for trend
    }

# Endpoint to add a question
@app.post("/questions", response_model=ResponseMsg, status_code=status.HTTP_201_CREATED)
async def add_question(question: QuestionIn):
    # Validate type and level
    if question.type not in ("writing", "reading"):
        raise HTTPException(status_code=400, detail="Type must be 'writing' or 'reading'.")
    if question.level not in ("beginner", "intermediate", "advanced"):
        raise HTTPException(status_code=400, detail="Level must be 'beginner', 'intermediate', or 'advanced'.")
    
    # Check for existing ID
    query_check = questions_table.select().where(questions_table.c.id == question.id)
    existing = await database.fetch_one(query_check)
    if existing:
        raise HTTPException(status_code=400, detail=f"Question with id '{question.id}' already exists.")
    
    # Insert into the database
    query_insert = questions_table.insert().values(**question.dict())
    await database.execute(query_insert)
    
    return {"success": True, "message": f"Question '{question.id}' added successfully."}