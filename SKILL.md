---
name: gdrive
description: Interact with Google Drive — upload, download, list, create folders, share, and get file info. Use when the user wants to do anything with Google Drive files or folders.
allowed-tools: Bash
argument-hint: [upload|download|list|mkdir|delete|share|info] [file/folder]
---

# Google Drive Skill

Use the gdrive.py helper script for all Drive operations:

```
python3 ${CLAUDE_SKILL_DIR}/gdrive.py <command> [options]
```

## Commands

**Upload a file:**
```bash
python3 ${CLAUDE_SKILL_DIR}/gdrive.py upload <local_path> [--folder <folder_name_or_id>]
```

**List files:**
```bash
python3 ${CLAUDE_SKILL_DIR}/gdrive.py list [--folder <folder>] [--query <search_term>]
```

**Download a file:**
```bash
python3 ${CLAUDE_SKILL_DIR}/gdrive.py download <file_name_or_id> [--out <local_path>]
```
Google Docs/Sheets/Slides are auto-exported to PDF/XLSX.

**Create a folder:**
```bash
python3 ${CLAUDE_SKILL_DIR}/gdrive.py mkdir <folder_name> [--parent <parent_folder>]
```

**Delete a file:**
```bash
python3 ${CLAUDE_SKILL_DIR}/gdrive.py delete <file_name_or_id>
```

**Share a file:**
```bash
python3 ${CLAUDE_SKILL_DIR}/gdrive.py share <file_name_or_id> --email <email> [--role reader|writer|commenter]
```

**Get file info:**
```bash
python3 ${CLAUDE_SKILL_DIR}/gdrive.py info <file_name_or_id>
```

## Instructions for Claude

- Always use the Bash tool to run these commands
- Quote file names that contain spaces
- If the user says "upload to Drive" without specifying a folder, upload to root
- After uploading, always show the shareable link from the output
- If auth fails, tell the user to delete `${CLAUDE_SKILL_DIR}/token.json` and try again
- If multiple files match a name, use `list --query` first to find the exact ID
- Never expose or log the contents of client_secret.json or token.json
