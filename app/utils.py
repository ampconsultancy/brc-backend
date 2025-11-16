import os
import re
import traceback
from datetime import datetime
import pdfplumber
from pdf2image import convert_from_path
import pytesseract
import fitz

STANDARD_CURRENCIES = {
    'USD','INR','EUR','GBP','JPY','AUD','CAD','CHF','CNY','HKD','NZD','SGD',
    'KRW','MYR','IDR','THB','PHP','VND','ZAR','AED','AFN','DZD','BDT','BHD',
    'BND','BRL','CLP','COP','CZK','DKK','EGP','FJD','GHS','HUF','IQD','ILS',
    'JOD','KES','KWD','LKR','MAD','MXN','NGN','NOK','OMR','PEN','PKR','QAR',
    'RON','RUB','SAR','SEK','TND','TRY','UAH','UYU','ZMW'
}

def is_pdf_encrypted(path):
    try:
        doc = fitz.open(path)
        e = doc.is_encrypted
        doc.close()
        return e
    except:
        return True

def extract_text_pdfplumber(path):
    try:
        text = ""
        with pdfplumber.open(path) as pdf:
            for p in pdf.pages:
                text += (p.extract_text() or "") + "\n"
                if len(text) > 1500:
                    break
        return text[:1500]
    except:
        return ""

def extract_text_ocr(path, poppler_path):
    try:
        images = convert_from_path(path, poppler_path=poppler_path)
        out = ""
        for img in images:
            out += pytesseract.image_to_string(img) + "\n"
            if len(out) > 1500:
                break
        return out[:1500]
    except:
        return ""

def normalize_date(raw):
    for fmt in ("%Y-%m-%d","%Y/%m/%d","%d-%m-%Y","%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%d-%m-%Y")
        except:
            pass
    return raw

def extract_value(text):
    m = re.search(r"Net Realised Value[:\-]?\s*([\d,]+\.\d+)",text,re.I)
    if m:
        return f"{float(m.group(1).replace(',','')):.4f}"
    nums = re.findall(r"\b\d+\.\d+\b", text)
    if nums:
        return f"{max(float(x) for x in nums):.4f}"
    return ""

def extract_currency(text):
    matches = re.findall(r"\b[A-Z]{3}\b", text)
    for m in matches:
        if m in STANDARD_CURRENCIES:
            return m
    return ""

def extract_brc_no(text):
    m = re.search(r"Certificate\s*No\.?\s*[:\-]?\s*([A-Za-z0-9\-\/]+)", text, re.I)
    return m.group(1) if m else ""

def extract_firm(text):
    m = re.search(r"Firm(?:'s)? Name[:\-]?\s*(.+)", text, re.I)
    return m.group(1).strip() if m else ""

def extract_sb(text):
    m = re.search(r"Shipping Bill.*?No\.?\s*([0-9]{6,10})", text, re.I)
    sb = m.group(1) if m else ""
    d = re.search(r"Shipping Bill.*?Date\s*([0-9\/\-]{8,10})", text, re.I)
    date = normalize_date(d.group(1)) if d else ""
    return sb, date

def extract_real_date(text):
    m = re.search(r"Date of Realisation.*?([0-9\/\-]{8,10})", text, re.I)
    return normalize_date(m.group(1)) if m else ""

def extract_data(text):
    data = {}
    data["Firm Name"] = extract_firm(text)
    sb, dt = extract_sb(text)
    data["Shipping Bill Number"] = sb
    data["Shipping Bill Date"] = dt
    data["Values"] = extract_value(text)
    data["Currency Code"] = extract_currency(text)
    data["Bank Realisation Certificate No"] = extract_brc_no(text)
    data["Date of Realisation of Money by Bank"] = extract_real_date(text)
    return data

def process_pdf(path, poppler_path="/usr/bin"):
    if is_pdf_encrypted(path):
        return {"error":"encrypted"}

    text = extract_text_pdfplumber(path)
    if len(text.strip()) < 50:
        text = extract_text_ocr(path, poppler_path)

    return extract_data(text)
