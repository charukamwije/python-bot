# 🔎 Research Bot

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Microsoft 365 Agents SDK](https://img.shields.io/badge/Microsoft_365-Agents_SDK-5E5E5E)
![Azure OpenAI](https://img.shields.io/badge/Azure-OpenAI-0078D4)

A research assistant for business intelligence analysts, built on the Microsoft 365 Agents SDK for Python. It collects research details, sets analysis parameters, and writes a report with Azure OpenAI.

**Jump to:** [Quick start](#quick-start) · [Workflows](#workflows) · [How it works](#how-it-works) · [Tests](#tests) · [Troubleshooting](#troubleshooting) · [Limitations](#limitations)

## Quick start

You need Python 3.11 or newer, and an Azure OpenAI resource with a deployed chat model.

**1. Get the code and install the packages**

<details open>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
git clone https://github.com/charukamwije/python-bot.git
cd python-bot
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

</details>

<details>
<summary><b>macOS / Linux</b></summary>

```bash
git clone https://github.com/charukamwije/python-bot.git
cd python-bot
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

On these systems, use `.venv/bin/python` in the commands below.

</details>

**2. Fill in the Azure OpenAI values in `.env`.** Git ignores this file. Never share it.

**3. Start the bot**

```powershell
.venv\Scripts\python.exe main.py
```

**4. Open <http://localhost:3978> in your browser**

Use the buttons or type a message. **New chat** clears the research details but keeps your preferred format.

To chat in a terminal instead, run `.venv\Scripts\python.exe chat.py` while the bot is running.

## Workflows

| Type this | What it asks |
|---|---|
| `data collection` | Company, topic and timeframe |
| `analysis parameters` | Trend, comparison or summary |
| `report generation` | Short summary or full report, then display or email |

`status`, `set format`, `cancel` and `help` work at any time. You can switch workflows without losing saved answers.

If an answer is missing, invalid or unclear (such as "maybe"), the bot explains the options and asks again. It never picks for you.

## How it works

```mermaid
flowchart LR
    A[Incoming activity] --> B[Load state]
    B --> C[Before turn:<br/>log once, anonymized]
    C --> D{AgentApplication<br/>routes}
    D --> E[Data Collection]
    D --> F[Analysis Parameters]
    D --> G[Report Generation]
    G --> H[Azure OpenAI]
    E & F & G --> I[Save state and reply]
```

| State | Lasts for | Holds |
|---|---|---|
| User | Every conversation with that user | Preferred format |
| Conversation | The current conversation | Research details, analysis type, current step |
| Turn | One message | The current input |

<details>
<summary><b>What each file does</b></summary>

| File | Purpose |
|---|---|
| [`main.py`](main.py) | Web server at `/api/messages` |
| [`agent_core.py`](agent_core.py) | `AgentApplication`, routes and error handler |
| [`workflows.py`](workflows.py) | The three workflows |
| [`validation.py`](validation.py) | Input checks |
| [`state.py`](state.py) | State names and file storage |
| [`ai_client.py`](ai_client.py) | Azure OpenAI call and fallbacks |
| [`turn_logging.py`](turn_logging.py) | Anonymized turn logging |
| [`config.py`](config.py) | Settings from the environment |
| [`index.html`](index.html) | Chat page, served only when running locally |
| [`chat.py`](chat.py) | Terminal test client |

</details>

<details>
<summary><b>Security and privacy</b></summary>

- Credentials come only from environment variables.
- Logs hold keyed hashes of user and conversation IDs, plus the message length. They never hold the message text.
- Set `LOG_HASH_KEY` to keep those hashes the same after a restart.
- `.data/state.json` holds real user IDs and research details. Git ignores it.
- Without bot credentials, the bot accepts unauthenticated requests, but only from your own computer. With them, every request needs a valid token.

</details>

## Tests

The tests send real HTTP requests through the SDK and use a fake in place of Azure OpenAI.

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

## Troubleshooting

<details>
<summary><b>The test client can't reach the bot</b></summary>

Check that `main.py` is still running in another terminal and that the port matches. The default address is `http://127.0.0.1:3978/api/messages`.

</details>

<details>
<summary><b>"The analysis service isn't set up correctly"</b></summary>

Check the values in `.env`, then restart the bot:

- The endpoint should be `https://<resource>.openai.azure.com/`, with nothing after the final slash.
- The API version is Azure's API version, such as `2024-10-21`, not the model's version date.
- The deployment is the name you chose in Azure, which can differ from the model name.

The bot's log shows the error type and status code.

</details>

<details>
<summary><b><code>ModuleNotFoundError</code></b></summary>

Use the Python inside `.venv`, and install `requirements.txt` again.

</details>

## Limitations

- The model has no live data, so check reports before using them.
- Email isn't connected. The bot logs the choice, says nothing was sent, and shows the report in the chat.
- The preferred format changes the report's layout. The bot doesn't create PDF or spreadsheet files.
- State is stored in a local file, which suits a single process. Use Azure Blob or Cosmos DB storage when deployed.
