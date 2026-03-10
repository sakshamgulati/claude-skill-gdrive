# claude-skill-gdrive

A [Claude Code](https://claude.ai/claude-code) skill that lets you interact with Google Drive directly from your terminal — upload, download, list, share, and manage files without leaving your workflow.

---

## What it does

| Command | What it does |
|---|---|
| `upload` | Upload a local file to Drive (optionally into a folder) |
| `list` | List files, filter by folder or search term |
| `download` | Download a file (Google Docs/Sheets auto-export to PDF/XLSX) |
| `mkdir` | Create a folder |
| `delete` | Permanently delete a file (double confirmation required) |
| `share` | Share a file with an email address |
| `info` | Get full metadata for a file |

---

## Setup — Step by Step

### Step 1 — Install Python dependencies

```bash
pip install -r requirements.txt
```

Or install manually:
```bash
pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib
```

---

### Step 2 — Create a Google Cloud project and OAuth credentials

You need a free Google Cloud project to get API credentials. This takes about 5 minutes.

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Click **Select a project** → **New Project** → give it any name (e.g. `claude-gdrive`) → **Create**
3. In the left menu go to **APIs & Services** → **Library**
4. Search for **Google Drive API** → click it → click **Enable**
5. Go to **APIs & Services** → **OAuth consent screen**
   - Choose **External** → **Create**
   - Fill in App name (anything, e.g. `claude-gdrive`), User support email, Developer contact email
   - Click **Save and Continue** through the remaining steps
   - On the **Test users** screen, add your own Gmail address → **Save and Continue**
6. Go to **APIs & Services** → **Credentials**
   - Click **+ Create Credentials** → **OAuth client ID**
   - Application type: **Desktop app**
   - Name: anything (e.g. `claude-gdrive`)
   - Click **Create**
7. Click **Download JSON** on the credentials that were just created
8. Rename the downloaded file to `client_secret.json`

---

### Step 3 — Install the skill in Claude Code

```bash
# Create the skill directory
mkdir -p ~/.claude/skills/gdrive

# Copy the skill files
cp SKILL.md ~/.claude/skills/gdrive/
cp gdrive.py ~/.claude/skills/gdrive/

# Place your credentials in the skill directory
cp /path/to/client_secret.json ~/.claude/skills/gdrive/

# Lock down permissions (important)
chmod 600 ~/.claude/skills/gdrive/client_secret.json
```

---

### Step 4 — Authorize (first run only)

The first time you use the skill, it will open a browser window asking you to log in to Google and grant access to your Drive. This only happens once — the token is cached locally.

Run a quick test to trigger authorization:

```bash
python3 ~/.claude/skills/gdrive/gdrive.py list
```

A browser window will open → log in → grant access → done. You'll see your Drive files listed.

---

### Step 5 — Use it in Claude Code

```
/gdrive upload ~/Documents/report.pdf --folder "Work"
/gdrive list --folder "Projects"
/gdrive download "Q4 Report" --out ~/Downloads/Q4.pdf
/gdrive mkdir "2025 Tax Docs"
/gdrive share "budget.xlsx" --email colleague@example.com --role reader
```

Or just talk to Claude naturally:
> "Upload this file to my Drive in the Projects folder"
> "Download the latest version of Q4 Report"
> "Share budget.xlsx with my accountant as reader"

---

## Security notes

- `client_secret.json` and `token.json` are listed in `.gitignore` — they will never be committed if you fork this repo
- The token is stored locally at `~/.claude/skills/gdrive/token.json` with `600` permissions (owner read/write only)
- The skill requests the minimum required OAuth scope (`drive.file`) — it can only access files it created or that you explicitly open with it
- If you ever want to revoke access, go to [Google Account Permissions](https://myaccount.google.com/permissions) and remove the app

---

## Re-authorizing

If your token expires or you get an auth error:

```bash
rm ~/.claude/skills/gdrive/token.json
python3 ~/.claude/skills/gdrive/gdrive.py list
```

This will re-open the browser auth flow.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `client_secret.json not found` | Make sure you copied it to `~/.claude/skills/gdrive/` |
| `Access blocked: app not verified` | Go back to OAuth consent screen → add your email as a test user |
| `Token expired` | Delete `token.json` and re-run any command |
| `File not found` | Use `list --query <name>` to find the exact file name or ID |
| Multiple files match | The script will prompt you to pick one |

---

## License

MIT — use freely, modify as needed.
