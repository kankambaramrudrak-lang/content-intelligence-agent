# Content Intelligence Agent

**A multi-brand AI content strategist powered by Groq and Hindsight memory.**

Content Intelligence Agent helps marketing agencies understand content performance across multiple client brands. It validates uploaded content data, calculates performance metrics, recalls historical brand knowledge and generates evidence-grounded strategic recommendations.

## Problem

Marketing agencies manage multiple brands, each with different audiences, content strategies and performance patterns. Without persistent knowledge, teams repeatedly analyze the same information and risk making generic recommendations.

This project addresses that problem through a content strategist with persistent, brand-specific memory.

## Features

- **Multi-brand workspaces:** Separate workspaces for client brands.
- **CSV validation:** Validate uploaded content and performance data before analysis.
- **Performance analytics:** Calculate engagement metrics and identify content patterns.
- **Persistent memory:** Retain useful brand knowledge using Hindsight.
- **Contextual recall:** Retrieve relevant historical memories when answering strategic questions.
- **AI-powered recommendations:** Generate evidence-grounded recommendations using Groq.
- **Memory reflection:** Identify patterns from accumulated brand knowledge.
- **Data provenance:** Distinguish synthetic demo data from uploaded client data.

## Technology Stack

- Python 3.11+
- Streamlit
- Hindsight Cloud (`hindsight-client`)
- Groq API
- Pandas
- Pytest

## Architecture

1. The user selects an agency and brand workspace.
2. Content data is uploaded or synthetic demo data is loaded.
3. The data validation layer checks the dataset.
4. The analytics layer calculates supported metrics.
5. Validated information is retained in the selected brand's Hindsight memory bank.
6. When a question is asked, the strategist recalls relevant brand memories.
7. Groq generates recommendations using available metrics and recalled evidence.
8. Evidence and assumptions are presented separately.

Hindsight is an important part of the system, not merely a chat-history store. Brand-specific memory enables recommendations to use accumulated historical knowledge.

## Hindsight Memory Design

The project uses separate Hindsight memory banks for client brands.

- **Retain:** Store relevant brand content and performance knowledge.
- **Recall:** Retrieve memories relevant to the current strategic question.
- **Reflect:** Identify patterns from accumulated memories.
- **Brand isolation:** Use a server-selected brand context and strict brand-scoped memory retrieval.

Hindsight SDK interactions are centralized in `src/cia/memory/store.py`.

## Project Structure

```text
content-intelligence-agent/
├── app.py
├── src/
│   └── cia/
│       ├── agent/
│       ├── data/
│       ├── memory/
│       ├── ui/
│       └── ...
├── tests/
├── scripts/
├── demo_data/
├── docs/
├── .streamlit/
├── .env.example
├── .gitignore
├── requirements.txt
└── pytest.ini
```

## Getting Started

### Prerequisites

- Python 3.11 or newer
- A Groq API key
- A Hindsight Cloud account and API key

### Installation

Clone the repository:

```bash
git clone https://github.com/kankambaramrudrak-lang/content-intelligence-agent.git
cd content-intelligence-agent
```

Create and activate a virtual environment:

**Windows PowerShell**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### Environment Configuration

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

Add your own credentials to `.env`:

- `HINDSIGHT_BASE_URL`
- `HINDSIGHT_API_KEY`
- `GROQ_API_KEY`
- `GROQ_MODEL`

Configure the demo agency passwords using the variables shown in `.env.example`.

**Never commit your `.env` file or API keys.**

### Run the Application

```bash
python -m streamlit run app.py
```

Streamlit will provide a local browser URL.

## Demo Data

The repository includes synthetic datasets for SaaS, Fitness and Fashion brands.

These datasets are fictional examples intended for demonstration and testing. They should not be represented as real customer data.

## Testing

Run the offline test suite:

```bash
pytest -q
```

Some live integration tests require external service credentials and are opt-in.

## Known Limitations

- Authentication is intended for demonstration, not production deployment.
- Recommendations depend on the quality and quantity of available historical data.
- Small samples may not support reliable performance comparisons.
- Synthetic datasets are for demonstration purposes.
- Live Hindsight and Groq operations require valid credentials and network access.

## Project Context

Built for **HackwithHyderabad 4.0 — AI Agents That Learn Using Hindsight**.

The project demonstrates how persistent memory can help a content strategist move beyond one-time analysis and use accumulated brand knowledge to inform future decisions.
