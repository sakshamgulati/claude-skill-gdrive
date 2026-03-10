#!/usr/bin/env python3
"""
skill-gdrive: Google Drive helper script for Claude Code.

Usage:
  python3 gdrive.py upload <local_file> [--folder <folder_name_or_id>]
  python3 gdrive.py list [--folder <folder_name_or_id>] [--query <search>]
  python3 gdrive.py download <file_id_or_name> [--out <local_path>]
  python3 gdrive.py mkdir <folder_name> [--parent <parent_folder_name_or_id>]
  python3 gdrive.py delete <file_id_or_name>
  python3 gdrive.py share <file_id_or_name> --email <email> [--role reader|writer|commenter]
  python3 gdrive.py info <file_id_or_name>
"""

import os
import re
import sys
import json
import argparse
import unicodedata
from pathlib import Path

# ── Credential paths ──────────────────────────────────────────────────────────
# Support env overrides so credentials can live outside the script directory.
CREDS_DIR     = Path(os.environ.get("GDRIVE_CREDS_DIR", Path(__file__).parent))
CLIENT_SECRET = Path(os.environ.get("GDRIVE_CLIENT_SECRET", CREDS_DIR / "client_secret.json"))
TOKEN_FILE    = Path(os.environ.get("GDRIVE_TOKEN_FILE",    CREDS_DIR / "token.json"))

# ── Limits ────────────────────────────────────────────────────────────────────
MAX_UPLOAD_BYTES   = 5  * 1024 ** 3   # 5 GB
MAX_DOWNLOAD_BYTES = 2  * 1024 ** 3   # 2 GB

# ── OAuth scopes ──────────────────────────────────────────────────────────────
# drive.file  = only files this app created or opened (least privilege)
# drive       = full access — only used when drive.file is insufficient
SCOPES = ["https://www.googleapis.com/auth/drive.file"]

# ── Helpers ───────────────────────────────────────────────────────────────────

def _escape_query(value: str) -> str:
    """Escape user input for safe interpolation into Drive API query strings."""
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _safe_display(s: str) -> str:
    """Strip terminal-control / non-printable characters from a string."""
    return "".join(c for c in s if unicodedata.category(c) not in ("Cc", "Cf"))


def _safe_filename(name: str) -> str:
    """Sanitize a server-supplied filename to prevent path traversal."""
    name = Path(name).name          # strip any directory component
    name = name.lstrip(".")         # prevent hidden files (e.g. .bashrc)
    name = re.sub(r"[^\w\s.\-]", "_", name)
    return name or "download"


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_credentials():
    """Verify credentials exist and have secure permissions before use."""
    if not CLIENT_SECRET.exists():
        print(
            f"Error: OAuth client secret not found at {CLIENT_SECRET}\n"
            "Download it from: Google Cloud Console → APIs & Services → Credentials",
            file=sys.stderr,
        )
        sys.exit(1)

    if CLIENT_SECRET.stat().st_mode & 0o044:
        print(
            f"Warning: {CLIENT_SECRET} is readable by group/others.\n"
            f"  Run: chmod 600 {CLIENT_SECRET}",
            file=sys.stderr,
        )

    if TOKEN_FILE.is_symlink():
        print("Error: token.json is a symlink — refusing to load.", file=sys.stderr)
        sys.exit(1)

    if TOKEN_FILE.exists() and (TOKEN_FILE.stat().st_mode & 0o177):
        print(
            f"Warning: token.json has insecure permissions.\n"
            f"  Run: chmod 600 {TOKEN_FILE}",
            file=sys.stderr,
        )


def _write_token(token_json: str):
    """Write OAuth token with owner-only permissions (600)."""
    fd = os.open(str(TOKEN_FILE), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token_json)


def get_service():
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    _validate_credentials()

    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
            creds = flow.run_local_server(port=0)
        _write_token(creds.to_json())

    return build("drive", "v3", credentials=creds)


# ── Resolvers ─────────────────────────────────────────────────────────────────

def resolve_folder_id(service, name_or_id):
    """Resolve a folder name or ID to a Drive folder ID."""
    from googleapiclient.errors import HttpError

    if not name_or_id:
        return None

    # Try treating it as a literal ID first
    try:
        f = service.files().get(fileId=name_or_id, fields="id,mimeType").execute()
        if f.get("mimeType") == "application/vnd.google-apps.folder":
            return f["id"]
    except HttpError as e:
        if e.resp.status != 404:
            raise  # re-raise auth/permission/rate-limit errors

    # Fall back to name search with escaped input
    safe = _escape_query(name_or_id)
    results = service.files().list(
        q=f"name='{safe}' and mimeType='application/vnd.google-apps.folder' and trashed=false",
        fields="files(id,name)",
        pageSize=10,
        orderBy="modifiedTime desc",
    ).execute().get("files", [])

    return _pick_result(results, name_or_id)


def resolve_file_id(service, name_or_id):
    """Resolve a file name or ID to a Drive file ID."""
    from googleapiclient.errors import HttpError

    try:
        f = service.files().get(fileId=name_or_id, fields="id,name").execute()
        return f["id"]
    except HttpError as e:
        if e.resp.status != 404:
            raise

    safe = _escape_query(name_or_id)
    results = service.files().list(
        q=f"name='{safe}' and trashed=false",
        fields="files(id,name,mimeType,webViewLink)",
        pageSize=10,
        orderBy="modifiedTime desc",
    ).execute().get("files", [])

    return _pick_result(results, name_or_id)


def _pick_result(results, label):
    """If multiple matches, prompt user to choose. Returns ID or None."""
    if not results:
        return None
    if len(results) == 1:
        return results[0]["id"]

    # Multiple matches — ask user to disambiguate
    print(f"Multiple items match '{label}':")
    for i, f in enumerate(results):
        link = f.get("webViewLink", f["id"])
        print(f"  [{i}] {_safe_display(f['name'])} — {link}")
    choice = input("Enter number to select (or Enter to cancel): ").strip()
    if not choice.isdigit() or int(choice) >= len(results):
        print("Cancelled.")
        sys.exit(0)
    return results[int(choice)]["id"]


# ── Commands ──────────────────────────────────────────────────────────────────

def cmd_upload(service, args):
    import mimetypes
    from googleapiclient.http import MediaFileUpload

    path = Path(args.file).resolve()
    if not path.exists():
        print(f"Error: File not found: {path}", file=sys.stderr)
        sys.exit(1)

    file_size = path.stat().st_size
    if file_size > MAX_UPLOAD_BYTES:
        print(f"Error: File ({file_size:,} bytes) exceeds upload limit ({MAX_UPLOAD_BYTES:,} bytes).", file=sys.stderr)
        sys.exit(1)

    mime_type, _ = mimetypes.guess_type(str(path))
    mime_type = mime_type or "application/octet-stream"

    metadata = {"name": path.name}
    if args.folder:
        folder_id = resolve_folder_id(service, args.folder)
        if folder_id:
            metadata["parents"] = [folder_id]
        else:
            print(f"Warning: Folder '{args.folder}' not found — uploading to root.")

    media = MediaFileUpload(str(path), mimetype=mime_type, resumable=True)
    result = service.files().create(
        body=metadata, media_body=media, fields="id,name,webViewLink"
    ).execute()

    print(f"Uploaded: {result['name']}")
    print(f"ID:       {result['id']}")
    print(f"Link:     {result.get('webViewLink', 'N/A')}")


def cmd_list(service, args):
    query = "trashed=false"
    if args.folder:
        folder_id = resolve_folder_id(service, args.folder)
        if folder_id:
            query += f" and '{folder_id}' in parents"
    if args.query:
        safe = _escape_query(args.query)
        query += f" and name contains '{safe}'"

    results = service.files().list(
        q=query,
        fields="files(id,name,mimeType,size,modifiedTime,webViewLink)",
        orderBy="modifiedTime desc",
        pageSize=50,
    ).execute().get("files", [])

    if not results:
        print("No files found.")
        return

    print(f"{'Name':<45} {'Type':<20} {'Modified':<20} ID")
    print("-" * 110)
    for f in results:
        mime = f.get("mimeType", "").replace("application/vnd.google-apps.", "").replace("application/", "")
        modified = f.get("modifiedTime", "")[:10]
        name = _safe_display(f["name"])
        print(f"{name[:44]:<45} {mime[:19]:<20} {modified:<20} {f['id']}")


def cmd_download(service, args):
    import io
    from googleapiclient.http import MediaIoBaseDownload

    file_id = resolve_file_id(service, args.file)
    if not file_id:
        print(f"Error: File '{args.file}' not found.", file=sys.stderr)
        sys.exit(1)

    meta = service.files().get(fileId=file_id, fields="name,mimeType,size").execute()

    # Guard against large downloads
    file_size = int(meta.get("size") or 0)
    if file_size and file_size > MAX_DOWNLOAD_BYTES:
        print(f"Error: Remote file ({file_size:,} bytes) exceeds download limit ({MAX_DOWNLOAD_BYTES:,} bytes).", file=sys.stderr)
        sys.exit(1)

    # Build safe output path — prevent path traversal via server filename
    if args.out:
        out_path = Path(args.out).resolve()
    else:
        out_path = (Path.cwd() / _safe_filename(meta["name"])).resolve()

    # Ensure resolved path stays within cwd (only when path was auto-generated)
    if not args.out and not str(out_path).startswith(str(Path.cwd().resolve())):
        print("Error: Resolved output path escapes current directory.", file=sys.stderr)
        sys.exit(1)

    export_map = {
        "application/vnd.google-apps.document":     ("application/pdf", ".pdf"),
        "application/vnd.google-apps.spreadsheet":  ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
        "application/vnd.google-apps.presentation": ("application/pdf", ".pdf"),
    }

    mime = meta.get("mimeType", "")
    if mime in export_map:
        export_mime, ext = export_map[mime]
        if not out_path.suffix:
            out_path = out_path.with_suffix(ext)
        request = service.files().export_media(fileId=file_id, mimeType=export_mime)
    else:
        request = service.files().get_media(fileId=file_id)

    with io.FileIO(str(out_path), "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

    print(f"Downloaded: {out_path}")


def cmd_mkdir(service, args):
    metadata = {"name": args.name, "mimeType": "application/vnd.google-apps.folder"}
    if args.parent:
        parent_id = resolve_folder_id(service, args.parent)
        if parent_id:
            metadata["parents"] = [parent_id]

    result = service.files().create(body=metadata, fields="id,name,webViewLink").execute()
    print(f"Created folder: {result['name']}")
    print(f"ID:   {result['id']}")
    print(f"Link: {result.get('webViewLink', 'N/A')}")


def cmd_delete(service, args):
    from googleapiclient.errors import HttpError

    file_id = resolve_file_id(service, args.file)
    if not file_id:
        print(f"Error: '{args.file}' not found.", file=sys.stderr)
        sys.exit(1)

    meta = service.files().get(fileId=file_id, fields="name").execute()
    name = meta["name"]
    display_name = _safe_display(name)   # strip ANSI / control chars before display

    confirm1 = input(f"Are you sure you want to permanently delete '{display_name}'? (yes/no): ").strip().lower()
    if confirm1 != "yes":
        print("Deletion cancelled.")
        sys.exit(0)

    confirm2 = input("This cannot be undone. Type the file name to confirm: ").strip()
    if confirm2 != name:
        print("Name didn't match. Deletion cancelled.")
        sys.exit(0)

    try:
        service.files().delete(fileId=file_id).execute()
        print(f"Deleted: {display_name} ({file_id})")
    except HttpError as e:
        print(f"Error deleting file: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_share(service, args):
    from googleapiclient.errors import HttpError

    # Validate email format locally before hitting the API
    if not EMAIL_RE.match(args.email):
        print(f"Error: '{args.email}' is not a valid email address.", file=sys.stderr)
        sys.exit(1)

    file_id = resolve_file_id(service, args.file)
    if not file_id:
        print(f"Error: '{args.file}' not found.", file=sys.stderr)
        sys.exit(1)

    meta = service.files().get(fileId=file_id, fields="name").execute()
    display_name = _safe_display(meta["name"])

    confirm = input(f"Share '{display_name}' with {args.email} as {args.role}? (yes/no): ").strip().lower()
    if confirm != "yes":
        print("Sharing cancelled.")
        sys.exit(0)

    try:
        permission = {"type": "user", "role": args.role, "emailAddress": args.email}
        service.permissions().create(
            fileId=file_id, body=permission, sendNotificationEmail=False
        ).execute()
        print(f"Shared '{display_name}' with {args.email} as {args.role}")
    except HttpError as e:
        print(f"Error sharing file: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_info(service, args):
    file_id = resolve_file_id(service, args.file)
    if not file_id:
        print(f"Error: '{args.file}' not found.", file=sys.stderr)
        sys.exit(1)
    f = service.files().get(
        fileId=file_id,
        fields="id,name,mimeType,size,createdTime,modifiedTime,webViewLink,parents,owners",
    ).execute()
    print(json.dumps(f, indent=2))


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="skill-gdrive: Google Drive CLI for Claude Code")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("upload");   p.add_argument("file"); p.add_argument("--folder", default=None)
    p = sub.add_parser("list");     p.add_argument("--folder", default=None); p.add_argument("--query", default=None)
    p = sub.add_parser("download"); p.add_argument("file"); p.add_argument("--out", default=None)
    p = sub.add_parser("mkdir");    p.add_argument("name"); p.add_argument("--parent", default=None)
    p = sub.add_parser("delete");   p.add_argument("file")
    p = sub.add_parser("share");    p.add_argument("file"); p.add_argument("--email", required=True); p.add_argument("--role", default="reader", choices=["reader", "writer", "commenter"])
    p = sub.add_parser("info");     p.add_argument("file")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    service = get_service()
    {
        "upload":   cmd_upload,
        "list":     cmd_list,
        "download": cmd_download,
        "mkdir":    cmd_mkdir,
        "delete":   cmd_delete,
        "share":    cmd_share,
        "info":     cmd_info,
    }[args.command](service, args)


if __name__ == "__main__":
    main()
