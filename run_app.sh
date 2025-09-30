
#!/usr/bin/env bash
set -e
echo "Setting up Nasi locally..."
if [ ! -d "venv" ]; then
  python3 -m venv venv
fi
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
echo "To fetch Vosk models run: python fetch_models.py"
echo "Starting app..."
python app.py
