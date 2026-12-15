"""Pre-merge test against the real Spotify account.

Runs the same code main.py uses, with the real credentials, but only writes to
one private playlist kept for testing, so your archive playlists are untouched:

1. scrapes this week's Discover Weekly page and checks it returns tracks
2. refreshes the access token
3. lists your playlists (GET /me/playlists) and reads the current archive
   playlist if it exists (GET /playlists/{id}/items)
4. finds or creates the private test playlist (POST /me/playlists)
5. empties it (PUT /playlists/{id}/items), adds Discover Weekly tracks with
   add_tracks_to_playlist (POST /playlists/{id}/items), reads them back and
   checks a second run adds nothing (the duplicate check)

Exits non-zero on any failure, so the GitHub check goes red.
"""
import logging
import sys
from datetime import datetime

import spotipy

import main as app

logger = logging.getLogger("smoke_test")

TEST_PLAYLIST_NAME = "[Test] Discover Weekly Archive pre-merge check"


def all_playlists(sp):
    playlists, offset = [], 0
    while True:
        batch = sp.current_user_playlists(limit=50, offset=offset)["items"]
        if not batch:
            return playlists
        playlists.extend(batch)
        offset += 50


def check(condition, message):
    if not condition:
        logger.error(f"FAILED: {message}")
        sys.exit(1)
    logger.info(f"ok: {message}")


def run():
    tracks = app.getDiscoverWeeklyTracks()
    check(len(tracks) > 0, f"scraped {len(tracks)} Discover Weekly tracks")
    check(all(t.startswith("spotify:track:") for t in tracks), "scraped values are track URIs")

    sp = spotipy.Spotify(auth=app.refresh_access_token(app.REFRESH_ACCESS_TOKEN))
    logger.info("ok: refreshed access token")

    playlists = all_playlists(sp)
    check(len(playlists) > 0, f"listed {len(playlists)} playlists with GET /me/playlists")

    month_name = f"Discover Weekly Archive {datetime.now().strftime('%B %Y')}"
    archive = next((p for p in playlists if p["name"] == month_name), None)
    if archive:
        existing = app.get_playlist_track_uris(sp, archive["id"])
        check(len(existing) > 0, f"read {len(existing)} tracks from '{month_name}' with GET /playlists/{{id}}/items")
    else:
        logger.info(f"skip: '{month_name}' doesn't exist yet, so there's no real archive to read")

    test = next((p for p in playlists if p["name"] == TEST_PLAYLIST_NAME), None)
    if test:
        test_id = test["id"]
        logger.info("ok: reusing the private test playlist")
    else:
        test_id = sp.current_user_playlist_create(
            name=TEST_PLAYLIST_NAME,
            public=False,
            description="Used by the Discover Weekly Archive pre-merge test. Safe to delete.",
        )["id"]
        check(bool(test_id), "created the private test playlist with POST /me/playlists")

    sample = list(dict.fromkeys(tracks))[:5]
    sp.playlist_replace_items(test_id, [])
    check(len(app.get_playlist_track_uris(sp, test_id)) == 0, "emptied the test playlist with PUT /playlists/{id}/items")

    added = app.add_tracks_to_playlist(sp, test_id, sample)
    check(added == len(sample), f"added {added} tracks with POST /playlists/{{id}}/items")

    stored = app.get_playlist_track_uris(sp, test_id)
    check(set(sample) == stored, "the test playlist holds exactly the tracks that were added")

    check(app.add_tracks_to_playlist(sp, test_id, sample) == 0, "a second run adds nothing (duplicate check works)")

    logger.info("All checks passed")


if __name__ == "__main__":
    run()
