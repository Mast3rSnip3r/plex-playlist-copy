# plex-playlist-copy

Copy all playlists from one Plex home user to another via the Plex API.

## Requirements

- Python 3 (stdlib only, no pip installs)
- A Mac/Linux/Windows terminal with network access to your Plex server and plex.tv
- The **admin** account's `X-Plex-Token` (from https://app.plex.tv → your account, or any valid token of the Plex Home owner)

## Usage

Interactive:

```bash
python3 plex_playlist_copy.py
```

Non-interactive:

```bash
python3 plex_playlist_copy.py \
  --server http://127.0.0.1:32400 \
  --token <admin X-Plex-Token> \
  --source <source home user title> \
  --dest <destination home user title>
```

Flags:

| Flag | Meaning |
|---|---|
| `--dry-run` | Show what would be created/skipped; create nothing |
| `--allow-partial` | Create playlists even if some items are blocked by the destination's rating restrictions (blocked items are omitted) |

## Behavior

1. Resolves both home users on plex.tv and fetches each user's per-server access token (as admin, via `/api/servers/<machineId>/shared_servers`).
2. Reads every playlist of the **source** user, including the exact item order.
3. Scans which library items the **destination** user can actually see (rating restrictions apply).
4. Creates each playlist on the destination with `POST /playlists`, **only when every item is visible** — otherwise the playlist is skipped (unless `--allow-partial`).
5. Playlists that already exist on the destination (same title) are skipped.

## Notes

- Home users are matched by their Plex **display title** (case-insensitive), e.g. the name shown in the user switcher.
- The destination user must be a member of the Plex Home and have access to the server.
- Tokens are only held in memory and never written to disk by this script.
