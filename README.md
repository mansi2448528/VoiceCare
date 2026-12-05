# VoiceCare

VoiceCare is a beginner-friendly Python project that turns customer reviews into clear product insights.

It includes a **Streamlit dashboard** that:
- uploads a CSV of ChatGPT customer reviews
- can collect public Google Play reviews
- cleans and analyzes reviews
- groups reviews into themes (up to 5)
- finds subscription/payment confusion with supporting evidence
- uses a simple **RAG** system (TF-IDF + cosine similarity) to ground insights in real reviews
- generates a **Weekly Product Pulse** and a **Fee Explainer**
- requires **human approval** before publishing to a Make webhook

> **Important:** The file `data/sample_reviews.csv` is **demonstration data only**. It is clearly labeled for learning/testing and must **not** be presented as genuine customer reviews.

## Project structure

```text
VoiceCare/
├── app.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
├── data/
│   └── sample_reviews.csv          # DEMONSTRATION DATA ONLY
├── integrations/
│   ├── __init__.py
│   └── make_webhook.py
└── src/
    ├── __init__.py
    ├── review_analyzer.py
    ├── rag_pipeline.py
    ├── pulse_generator.py
    ├── fee_explainer.py
    └── approval_workflow.py
```

## What the app does

### 1. Review analysis
- Cleans review text
- Performs simple sentiment analysis (Positive / Neutral / Negative)
- Clusters reviews into up to **5 themes** using **TF-IDF + KMeans**
- Shows the **top 3 themes**
- Extracts **3 genuine customer quotes** (real reviews from the dataset)
- Detects recurring **subscription/payment confusion** and shows counts + evidence

### 2. Simple RAG (grounded insights)
VoiceCare uses a simple Retrieval-Augmented Generation (RAG) approach:
- **TF-IDF vectorization** converts review text into numbers
- **cosine similarity** finds the most relevant reviews for a question/theme
- Generated insights are grounded in retrieved review evidence

### 3. Weekly Product Pulse
The app generates a draft pulse (max 250 words) with:
- top themes
- 3 real customer quotes
- key observation
- 3 product recommendations

### 4. Fee Explainer
The app generates a fee explainer (max 6 bullet points) only when fee confusion is supported by reviews.
It includes:
- neutral, factual language
- 2 official OpenAI Help Center links
- last checked date

If reviews do not support a fee issue, the app does **not** invent one.

### 5. Approval workflow (human-in-the-loop)
- Shows generated outputs for review
- Lets you edit the text
- Requires an explicit approval checkbox
- Requires an **Approve and Publish** button
- Does **not** call external services before approval
- After approval:
  - sends JSON to a configured Make webhook, **or**
  - allows simulated approval and JSON download if no webhook is configured
- Never sends emails automatically

## Requirements

- Python 3.10+ (recommended)
- pip

## Installation (Windows / macOS / Linux)

1. Open a terminal in the `VoiceCare` folder.

2. (Optional but recommended) create a virtual environment:

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. (Optional) create your `.env` file:

```bash
copy .env.example .env   # Windows
# or
cp .env.example .env     # macOS/Linux
```

Then edit `.env` if you want:
- `OPENAI_API_KEY` (optional, for AI wording)
- `MAKE_WEBHOOK_URL` (optional, for publishing approved JSON)

## Run the app

```bash
streamlit run app.py
```

Streamlit will open the dashboard in your browser (usually at `http://localhost:8501`).

## How to use

1. **Load reviews**
   - Upload a CSV with a `review_text` column, or
   - Click **Use demo data** (demonstration only), or
   - Enter a Google Play app ID and click **Collect Google Play reviews**

2. **Run analysis**
   - Click **Run analysis** to clean text, detect sentiment, cluster themes, and build the RAG index.

3. **Generate outputs**
   - Generate the Weekly Product Pulse
   - Generate the Fee Explainer

4. **Approve and publish**
   - Edit the drafts if needed
   - Tick the approval checkbox
   - Click **Approve and Publish**
   - If `MAKE_WEBHOOK_URL` is set, the JSON is sent to Make
   - If not set, you can simulate approval and download the JSON

## CSV format

Minimum recommended column:
- `review_text`

Optional columns (helpful):
- `date`
- `rating`
- `review_id`
- `source`

## Notes for beginners

- The app works without OpenAI. The built-in fallback generates grounded summaries from the analysis.
- The Google Play scraper collects publicly available reviews for the app ID you provide.
- The RAG system is intentionally simple so you can read and understand the code.
- Always review generated text before publishing.

## Safety / integrity rules built into the app

- Demo data is labeled as demonstration data.
- Fee explainer is only created when supported by review evidence.
- No issue is invented.
- No external publishing call happens before explicit approval.
- No emails are sent automatically.
