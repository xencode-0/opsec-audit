# opsec-audit

A private checklist that scores your personal operational security and tells you what to fix first.

You answer 38 questions about your accounts, devices, network and habits. `opsec-audit` turns the answers into a risk score, points out weaknesses that are worse in combination, and builds an ordered action plan. Everything runs on your own computer: there is no account, no database, no cookies and no outside connection.

![Results page showing the overall score, a score for each area and combined risks](docs/screenshots/results.png)

## Features

- **Interactive checklist** covering account security, devices, network, digital footprint, social engineering, browsing and backups
- **Weighted risk scoring**, where a missing critical control limits the overall score
- **Four profiles** (everyday, remote worker, public-facing, developer) that shift the priorities
- **Combined risks** that spot dangerous pairs, such as reused passwords plus an unprotected mailbox
- **Personal recommendations** sorted by how much risk they remove, with steps and a time estimate
- **Reports** as self-contained HTML, Markdown or JSON
- **Save and reload answers** as a file you control
- **Command line mode** for producing reports from a saved file

## Privacy by design

The questions ask about habits, never about identities. The tool does not ask for names, addresses, usernames or passwords, and it cannot look up other people. Answers live in the browser tab, are scored in memory by the local server, and are only written to disk when you export them.

## Installation

Requires Python 3.11 or newer.

```bash
git clone https://github.com/xencode-0/opsec-audit.git
cd opsec-audit
python -m venv .venv
```

Activate the environment with `.venv\Scripts\activate` on Windows, or `source .venv/bin/activate` on macOS and Linux. Then:

```bash
pip install -r requirements.txt
```

## Usage

Start the web interface. It opens at `http://127.0.0.1:5050`.

```bash
python -m opsec_audit
```

Use another port, or do not open a browser:

```bash
python -m opsec_audit serve --port 8080 --no-browser
```

Create a report from a saved answers file:

```bash
python -m opsec_audit report examples/sample-answers.json --format html --output opsec-report.html
```

![Checklist page with questions about account security](docs/screenshots/checklist.png)

## How the score works

Each question has a weight from 1 to 5. "No" counts the full weight as risk, "Partly" counts half, "Yes" counts none, and "N/A" is left out. [docs/scoring.md](docs/scoring.md) explains the calculation, the critical cap and the combined risks.

## Project structure

```
opsec_audit/
  data/checklist.json   questions, profiles and combined risks
  catalog.py            loads and validates the checklist
  scoring.py            pure scoring logic
  reports.py            JSON, Markdown and HTML output
  app.py                local web server
  templates/, static/   interface
tests/                  scoring, report, API and command line tests
```

To change or add questions, edit `checklist.json`. It is validated when the program starts.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Limitations

The result is only as accurate as your answers. This is a self-assessment, not a technical scan, and a high score does not guarantee safety.

## License

[MIT](LICENSE)
