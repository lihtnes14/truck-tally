import html
from datetime import date

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse

from .. import db
from ..config import DEFAULT_LANGUAGE
from ..schemas import EntryCreate, EntryUpdate, SessionCreate, SessionUpdate
from ..services.llm_service import extract_trip_fields
from ..services.stt_service import transcribe_wav_bytes

router = APIRouter(prefix="/api", tags=["billing"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/sessions")
def list_sessions() -> dict:
    return {"sessions": db.list_sessions()}


@router.post("/sessions")
def create_session(payload: SessionCreate) -> dict:
    return {"session": db.create_session(title=payload.title, customer_name=payload.customer_name)}


@router.get("/sessions/{session_id}")
def get_session(session_id: str) -> dict:
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"session": session}


@router.patch("/sessions/{session_id}")
def update_session(session_id: str, payload: SessionUpdate) -> dict:
    session = db.update_session(session_id, title=payload.title, customer_name=payload.customer_name)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"session": session}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str) -> dict:
    if not db.delete_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"ok": True}


@router.post("/sessions/{session_id}/entries")
def add_manual_entry(session_id: str, payload: EntryCreate) -> dict:
    if not db.get_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    entry_date = payload.date or date.today().strftime("%d-%m-%Y")
    stops = [s.strip() for s in payload.route.replace("->", "→").split("→") if s.strip()] if payload.route else []
    session = db.add_entry(
        session_id=session_id,
        entry_date=entry_date,
        dc_number=payload.dc_number,
        stops=stops,
        route=payload.route,
        price=payload.price,
    )
    return {"session": session}


@router.patch("/sessions/{session_id}/entries/{entry_id}")
def edit_entry(session_id: str, entry_id: int, payload: EntryUpdate) -> dict:
    fields = payload.model_dump(exclude_unset=True)
    session = db.update_entry(session_id, entry_id, fields)
    if not session:
        raise HTTPException(status_code=404, detail="Entry or session not found")
    return {"session": session}


@router.delete("/sessions/{session_id}/entries/{entry_id}")
def remove_entry(session_id: str, entry_id: int) -> dict:
    session = db.delete_entry(session_id, entry_id)
    if not session:
        raise HTTPException(status_code=404, detail="Entry or session not found")
    return {"session": session}


@router.post("/sessions/{session_id}/voice")
async def process_voice_entry(
    session_id: str,
    audio: UploadFile = File(...),
    language: str = Form(DEFAULT_LANGUAGE),
) -> dict:
    if not db.get_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")

    wav_bytes = await audio.read()
    try:
        stt = transcribe_wav_bytes(wav_bytes, language=language)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"STT failed: {exc}") from exc

    extracted = None
    llm_error = None
    if stt.text:
        try:
            extracted = extract_trip_fields(stt.text, alternatives=stt.alternatives)
            if any(extracted.get(k) for k in ("dc_number", "route", "price", "date")):
                db.add_entry(
                    session_id=session_id,
                    entry_date=extracted.get("date") or date.today().strftime("%d-%m-%Y"),
                    dc_number=extracted.get("dc_number"),
                    stops=extracted.get("stops"),
                    route=extracted.get("route"),
                    price=extracted.get("price"),
                    transcript=stt.text,
                )
        except Exception as exc:
            llm_error = str(exc)

    session = db.get_session(session_id)
    return {
        "transcript": stt.text,
        "language": stt.language,
        "extracted": extracted,
        "llm_error": llm_error,
        "session": session,
    }


@router.get("/sessions/{session_id}/paper", response_class=HTMLResponse)
def paper_invoice(session_id: str) -> str:
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    rows_html = ""
    for idx, item in enumerate(session["entries"], start=1):
        p = f"{float(item['price']):,.2f}" if item.get("price") is not None else "-"
        rows_html += (
            f"<tr><td>{idx}</td>"
            f"<td>{html.escape(str(item.get('date') or '-'))}</td>"
            f"<td>{html.escape(str(item.get('dc_number') or '-'))}</td>"
            f"<td>{html.escape(str(item.get('route') or '-'))}</td>"
            f"<td class='num'>{p}</td></tr>"
        )
    if not rows_html:
        rows_html = "<tr><td colspan='5' style='text-align:center;color:#666;padding:18px'>No trip entries yet.</td></tr>"

    return f"""<!doctype html><html><head><meta charset='utf-8'><title>PA TRANSPORT - {html.escape(session['bill_number'])}</title>
<style>
  @page {{ size: A4; margin: 14mm; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; color: #111; background: #e5e7eb; margin: 0; padding: 20px; }}
  .toolbar {{ max-width: 210mm; margin: 0 auto 12px; display: flex; justify-content: flex-end; }}
  .print-btn {{ padding: 8px 16px; background: #111827; color: #fff; border: none; border-radius: 6px; font-weight: 600; cursor: pointer; }}
  .sheet {{ max-width: 210mm; min-height: 270mm; margin: 0 auto; background: #fff; padding: 18mm 16mm; box-shadow: 0 2px 12px rgba(0,0,0,.12); box-sizing: border-box; display: flex; flex-direction: column; }}
  .hdr {{ display: flex; justify-content: space-between; border-bottom: 2px solid #111; padding-bottom: 10px; margin-bottom: 14px; }}
  .title {{ font-size: 22px; font-weight: 800; letter-spacing: .04em; }}
  .sub {{ font-size: 12px; color: #444; margin-top: 2px; }}
  .meta {{ font-size: 13px; text-align: right; line-height: 1.5; }}
  .billto {{ margin-bottom: 14px; font-size: 13px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ border: 1px solid #222; padding: 7px 9px; text-align: left; }}
  th {{ background: #f3f4f6; font-weight: 700; text-transform: uppercase; font-size: 11px; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  tfoot td {{ font-weight: 700; background: #f9fafb; }}
  .sign {{ margin-top: auto; padding-top: 40px; display: flex; justify-content: space-between; font-size: 12px; }}
  .sign-box {{ border-top: 1px solid #111; width: 180px; text-align: center; padding-top: 4px; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .toolbar {{ display: none; }} .sheet {{ box-shadow: none; padding: 0; min-height: auto; }} }}
</style></head><body>
<div class='toolbar'><button class='print-btn' onclick='window.print()'>Print / Save PDF</button></div>
<div class='sheet'>
  <div class='hdr'>
    <div><div class='title'>PA TRANSPORT</div><div class='sub'><b>Ph:</b> +91 9092727679</div><div class='sub'>5/213 Veeramani Salai, OMR Road, Kandanchavadi 600096</div></div>
    <div class='meta'><div><b>Date:</b> {date.today().strftime('%d-%m-%Y')}</div><div><b>Bill No:</b> {html.escape(session['bill_number'])}</div></div>
  </div>
  <div class='billto'><b>Bill To:</b> {html.escape(session['customer_name'])}</div>
  <table>
    <thead><tr><th>S.No</th><th>Date</th><th>DC No.</th><th>Route</th><th class='num'>Amount (INR)</th></tr></thead>
    <tbody>{rows_html}</tbody>
    <tfoot><tr><td colspan='4'>Total (INR)</td><td class='num'>{session['total']:,.2f}</td></tr></tfoot>
  </table>
  <div class='sign'><div class='sign-box'>Receiver Signature</div><div class='sign-box'>Authorized Signatory</div></div>
</div></body></html>"""
