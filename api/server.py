from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
import shutil
import os
import tempfile
from preprocessing.pdf_to_text import extract_text_from_pdf
from evaluation.run_on_text import run_on_text
from evaluation.metrics import summarize_results, compliance_score
from api.auth import create_access_token, authenticate_user, verify_token


app = FastAPI(title="Legal Compliance AI API")

ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "*").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def health_check():
    return {"status": "API is running"}


@app.post("/token")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    token = create_access_token({"sub": user["username"]})
    return {"access_token": token, "token_type": "bearer"}


@app.post("/analyze")
async def analyze_contract(
    file: UploadFile = File(...),
    user: dict = Depends(verify_token)
):
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        raw_text = extract_text_from_pdf(buffer.name)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the file as a PDF")
    finally:
        os.remove(buffer.name)

    if not raw_text.strip():
        raise HTTPException(status_code=422, detail="No text found in the PDF. Scanned pages are not supported.")

    results, final_risk = run_on_text(raw_text)

    summary = summarize_results(results)
    score = compliance_score(summary)

    response = {
        "final_risk": final_risk,
        "compliance_score": score,
        "summary": summary,
        "results": results
    }

    return response
