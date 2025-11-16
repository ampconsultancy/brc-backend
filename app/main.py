from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from typing import List, Optional
import os, io, zipfile, shutil, tempfile
import pandas as pd
from .utils import process_pdf

app = FastAPI(title="BRC Processor API")

FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "https://ampconsultancy.in")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_KEY = os.getenv("API_KEY", "")  # set this in Render

MAX_UPLOAD_FILES = int(os.getenv("MAX_UPLOAD_FILES", "10"))
POPPLER_PATH = os.getenv("POPPLER_PATH", "/usr/bin")

def require_api_key(key):
    if API_KEY and key != API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.post("/process")
async def process_endpoint(
    files: List[UploadFile] = File(...),
    zip_results: Optional[bool] = Form(False),
    x_api_key: Optional[str] = Header(None)
):
    require_api_key(x_api_key)

    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(status_code=400, detail="Too many files")

    tmp = tempfile.mkdtemp()

    try:
        rows = []
        renamed_files = []

        for file in files:
            if not file.filename.lower().endswith(".pdf"):
                continue

            path = os.path.join(tmp, file.filename)
            with open(path, "wb") as f:
                f.write(await file.read())

            data = process_pdf(path, poppler_path=POPPLER_PATH)
            data["Original File"] = file.filename
            rows.append(data)

            if all([data.get("Firm Name"), data.get("Shipping Bill Number"),
                    data.get("Shipping Bill Date"), data.get("Values"),
                    data.get("Currency Code")]):
                new_name = f"{data['Firm Name']} - {data['Shipping Bill Number']} - {data['Shipping Bill Date']} - {data['Values']} - {data['Currency Code']}.pdf"
                safe = "".join(c for c in new_name if c not in r'\/:*?"<>|')
                new_path = os.path.join(tmp, safe)
                shutil.copyfile(path, new_path)
                renamed_files.append((new_path, safe))

        df = pd.DataFrame(rows)
        csv_bytes = df.to_csv(index=False).encode("utf-8")

        if zip_results:
            mem = io.BytesIO()
            with zipfile.ZipFile(mem, "w") as z:
                z.writestr("report.csv", csv_bytes)
                for p, n in renamed_files:
                    z.write(p, n)
            mem.seek(0)
            return StreamingResponse(mem, media_type="application/zip",
                                     headers={"Content-Disposition": "attachment; filename=output.zip"})

        return StreamingResponse(io.BytesIO(csv_bytes),
                                 media_type="text/csv",
                                 headers={"Content-Disposition": "attachment; filename=report.csv"})

    finally:
        shutil.rmtree(tmp, ignore_errors=True)
