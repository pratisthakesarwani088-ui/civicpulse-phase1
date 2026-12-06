# CivicPulse Phase 1: Data Foundation and Service Analytics

Built for Vidarbha Urja Vitaran Limited (simulated client) as part of the LogicVeda Data Science & Analytics internship.

**Client question:** Do rural consumers wait longer than the restoration standard allows, and where?

## Tech Stack
Python 3.11+, DuckDB, Parquet, pandas / Polars, pandera, Streamlit, pytest

## Setup
```bash
git clone https://github.com/pratisthakesarwani088-ui/civicpulse-phase1.git
cd civicpulse-phase1
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Mac / Linux
pip install -r requirements.txt
```

## Run the Pipeline
```bash
python run_pipeline.py
```
## Run with Docker
```bash
docker build -t civicpulse .
docker run --rm civicpulse
```
## Folder Structure
```
data/raw/          Client data files (not pushed to GitHub)
data/processed/    Cleaned data and DuckDB database
src/               Pipeline steps: loader, checks, warehouse, measures
dashboard/         Streamlit dashboard
tests/             Tests
run_pipeline.py    Runs the full pipeline with one command
```

## Team
Team No 6, LogicVeda