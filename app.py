
import os, threading, uuid, time
from flask import Flask, request, render_template, redirect, url_for, send_file, jsonify
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from vosk import Model, KaldiRecognizer
import wave, json, tempfile, subprocess

BASE = Path(__file__).parent
MODELS_DIR = BASE / "models"
EN_MODEL = MODELS_DIR / "vosk-en"
SW_MODEL = MODELS_DIR / "vosk-sw"

UPLOADS = BASE / "uploads"
OUTPUTS = BASE / "outputs"
UPLOADS.mkdir(exist_ok=True)
OUTPUTS.mkdir(exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "nasi-secret-2025")

TASKS = {}

def transcribe_with_vosk(wav_path, lang="en"):
    model_path = EN_MODEL if lang=="en" else SW_MODEL
    if not model_path.exists():
        raise FileNotFoundError(f"Vosk model for '{lang}' not found at {model_path}. Run fetch_models.py to download models.")
    wf = wave.open(str(wav_path), "rb")
    # convert audio to 16k mono if needed
    if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() not in (8000,16000,32000):
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp.close()
        try:
            subprocess.check_call(["ffmpeg","-y","-i", str(wav_path), "-ar", "16000", "-ac", "1", tmp.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            path_to_use = tmp.name
        except Exception:
            path_to_use = str(wav_path)
    else:
        path_to_use = str(wav_path)
    model = Model(str(model_path))
    rec = KaldiRecognizer(model, 16000)
    rec.SetWords(True)
    results = []
    with wave.open(path_to_use, "rb") as w:
        while True:
            data = w.readframes(4000)
            if len(data) == 0:
                break
            if rec.AcceptWaveform(data):
                res = json.loads(rec.Result())
                results.append(res.get("text",""))
    res = json.loads(rec.FinalResult())
    results.append(res.get("text",""))
    return " ".join([r for r in results if r])

def process_pdf_to_excel(task_id, pdf_path, lang="en", use_camelot=True):
    try:
        import pdfplumber
    except Exception:
        pdfplumber = None
    try:
        import camelot
        has_camelot = True
    except Exception:
        has_camelot = False
    out_xlsx = OUTPUTS / f"{Path(pdf_path).stem}_{task_id}.xlsx"
    TASKS[task_id] = {"status":"running", "pages_processed":0, "output":str(out_xlsx)}
    try:
        total = 0
        if pdfplumber:
            with pdfplumber.open(pdf_path) as pdf:
                total = len(pdf.pages)
        # streaming write
        from openpyxl import Workbook
        wb = Workbook(write_only=True)
        ws = wb.create_sheet(title="AllTables")
        superset = []
        header_written = False
        rows_written = 0
        for p in range(1, max(1,total)+1):
            TASKS[task_id]["pages_processed"] = p
            dfs = []
            if use_camelot and has_camelot:
                try:
                    tables = camelot.read_pdf(str(pdf_path), pages=str(p), flavor="stream")
                    for t in tables:
                        dfs.append(t.df)
                except Exception:
                    dfs = []
            if not dfs and pdfplumber:
                with pdfplumber.open(pdf_path) as pdf:
                    page = pdf.pages[p-1]
                    try:
                        tables = page.extract_tables()
                        for t in tables:
                            if t and len(t)>1:
                                import pandas as pd
                                df = pd.DataFrame(t[1:], columns=t[0])
                                dfs.append(df)
                    except Exception:
                        dfs = []
            if not dfs:
                # OCR fallback per page
                try:
                    from pdf2image import convert_from_path
                    import pytesseract
                    pages_imgs = convert_from_path(str(pdf_path), dpi=200, first_page=p, last_page=p)
                    if pages_imgs:
                        img = pages_imgs[0]
                        text = pytesseract.image_to_string(img, lang="eng" if lang=="en" else "swl")
                        import pandas as pd
                        df = pd.DataFrame({"line":[text]})
                        dfs.append(df)
                except Exception:
                    pass
            if dfs:
                # normalize
                def normalize_and_concat(dfs):
                    import pandas as pd
                    if not dfs:
                        return pd.DataFrame()
                    clean = []
                    for df in dfs:
                        if not isinstance(df, pd.DataFrame):
                            df = pd.DataFrame(df)
                        df.columns = [str(c).strip() for c in df.columns]
                        df = df.loc[:, ~(df.isnull().all())]
                        df = df.replace(r'^\s*$', pd.NA, regex=True)
                        clean.append(df)
                    all_cols = []
                    for df in clean:
                        for c in df.columns:
                            if c not in all_cols:
                                all_cols.append(c)
                    reindexed = [df.reindex(columns=all_cols) for df in clean]
                    big = pd.concat(reindexed, ignore_index=True, sort=False) if reindexed else pd.DataFrame()
                    return big
                big = normalize_and_concat(dfs)
                for c in big.columns:
                    if c not in superset:
                        superset.append(c)
                if not header_written:
                    ws.append(superset)
                    header_written = True
                for r in big.itertuples(index=False, name=None):
                    row_dict = dict(zip(big.columns, r))
                    out_row = [row_dict.get(c,"") for c in superset]
                    ws.append(out_row)
                    rows_written += 1
        wb.save(str(out_xlsx))
        TASKS[task_id]["status"] = "finished"
        TASKS[task_id]["rows_written"] = rows_written
        TASKS[task_id]["output"] = str(out_xlsx)
    except Exception as e:
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET","nasi-secret")

@app.route('/', methods=["GET","POST"])
def index_route():
    if request.method=="POST":
        f = request.files.get("pdf_file")
        lang = request.form.get("lang","en")
        if not f:
            return "No file", 400
        fname = f.filename
        uid = uuid.uuid4().hex
        save_path = UPLOADS / f"{uid}_{fname}"
        f.save(save_path)
        task_id = uuid.uuid4().hex
        TASKS[task_id] = {"status":"queued"}
        threading.Thread(target=process_pdf_to_excel, args=(task_id, save_path, lang, True), daemon=True).start()
        return redirect(url_for('status', task_id=task_id))
    return render_template('index.html')

@app.route('/status/<task_id>')
def status(task_id):
    info = TASKS.get(task_id)
    if not info:
        return "Unknown"
    return render_template('status.html', info=info, task_id=task_id)

@app.route('/progress/<task_id>')
def progress(task_id):
    info = TASKS.get(task_id)
    if not info:
        return jsonify({"error":"unknown"}), 404
    return jsonify(info)

@app.route('/download/<task_id>')
def download(task_id):
    info = TASKS.get(task_id)
    if not info or info.get('status')!='finished':
        return "Not ready", 404
    return send_file(info.get('output'), as_attachment=True)

if __name__=="__main__":
    app.run(host='0.0.0.0', port=5000, debug=True)
