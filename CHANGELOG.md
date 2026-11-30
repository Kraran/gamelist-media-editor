# Changelog

All notable changes to Gamelist Media Editor are documented in this file.

## [Unreleased]

### Added

- **Create the .m3u playlists** (`gme/m3u.py`, *Actions › Create the .m3u*, or the disc button of the selection bar for the ticked games): a background scan (progress, *Stop*) groups the ROM files of the system that carry a disc tag — `(Disc 1)`, `[Disc 01]`, `(Disk 2 of 3)`, `(Disk 1 of 2)(Side B)`, `(Disc A)`, `(Disc II)`, `(Disc One)`, `(CD2)`, or a trailing ` - Disc 1` — and share folder, name and extension once the tag is removed. Files are found like *Check ROMs* (media folders, `.cue` / `.gdi` tracks and arcade romset CHDs are skipped; discs already listed in a `.m3u` count). Each playlist follows the RetroBat / Batocera wikis: named like the discs without the disc tag (`Final Fantasy VII (USA) (Disc 1).chd` → `Final Fantasy VII (USA).m3u`, other tags kept), written next to the discs (also in a game sub-folder), bare file names only so EmulationStation hides the discs, the `.cue` / `.gdi` rather than the tracks, discs in play order, UTF-8 without BOM, LF line endings, a final line end, no blank line. With a selection, the other discs of the same game come along (marked *not ticked*). The gamelist gets a `.m3u` entry named without the disc tag, with the info, media and `id` of the most complete disc entry (Disc 1 on a tie); an existing entry is only completed; the disc entries get `<hidden>true</hidden>` (option, on by default; kept with their media). Not written, and explained: a single disc, a missing disc, two files for one disc, discs in several formats with no single complete set, discs in different folders, another `.m3u` listing some of the discs. A playlist that exists with other content is replaced only when *Replace this file* is ticked. The confirmation lists each file with its lines, the gamelist entry and the hidden entries. One dated backup, one undo step (*Create the .m3u*, the files stay on disk), Batocera reload; a gamelist changed since the scan asks for a new one. ROMs are never moved, renamed or deleted. Routes `GET /api/m3u`, `POST /api/m3u/scan`, `/apply`.
- **Disk-space cleanup** (`gme/diskspace.py`, *Actions › Disk-space cleanup*, or a system's button in the multi-system overview): a background scan (progress bar, *Stop*) reports the media size by type, the 20 biggest files, the unused media (same detection as the health check) and the potential savings, and lists the images that are too heavy: bigger than the maximum size of their type or heavier than a threshold. Defaults (all configurable, saved in `disk_cleanup.json`): image and title shot 1280×1280, thumbnail, box art and box back 800×800, cartridge 512×512, marquee and wheel 1024×512, mix 1024×1024, fan art, map and bezel 1920×1080; weight threshold 1024 KB; gains under 10 % (and 10 KiB) ignored. The *after* size comes from a real optimization, shown per file and in total, with a before / after preview. **Resize** (never upscales, aspect ratio kept, EXIF orientation applied), **recompress** (PNG lossless or 256 colours, JPEG / WebP quality 85) and an optional **opaque PNG → JPEG conversion** (off by default; only truly opaque, photographic images whose JPEG is at most 60 % of the best PNG; transparent images and the marquee, wheel, bezel, cartridge and box art types never become JPEGs). Animations, files whose format does not match their extension, unreadable and changed-since-scan files are skipped and counted. Apply runs as a background job (progress, *Stop* keeps what is done): each original is copied into a `.gme-trash` batch (manifest of kind `optimize`), the new file replaces it atomically (also on a network share), and, when an extension changes, the gamelist paths are updated in one dated backup and one undo step (*Disk cleanup*); ES-DE finds media by name and needs no tag. *Restore* (or *Quarantine › Restore*) puts the originals and the previous paths back; *Delete originals* frees the space. Unused media offer the health check's choices (quarantine, Recycle Bin, permanent deletion). Videos are only counted. Routes `GET /api/disk/options`, `POST /api/disk/scan`, `/preview`, `/apply`, `/unused`.
- **Multi-system overview**: *Media* column (size of the media files, tooltip with the number of images over 1 MB), total card, and a disk-space cleanup button per system.
- **Health check** (`gme/health.py`, *Actions › Health check*): one background scan (progress bar, *Stop*) that combines Check ROMs and Check media with relink candidates and incomplete info. Categories: media to relink (a free file at the usual place: `images/<rom>-image.png`, `-thumb`, `-marquee`, `videos/<rom>-video.mp4`, `manuals/<rom>-manual.pdf`, RetroBat's `downloaded_images/<rom>-boxart.png`…; case-insensitive extensions), missing media for chosen types (default: the system's required media), broken links, entries without a ROM, media outside the gamelist folder (absolute, drive letter, UNC, `..`), unused media, and games missing chosen info fields. Count cards filter, a search box narrows, the report exports as text. Fixes are confirmed with the list of changes and go through the usual save (dated backup, atomic write, one undo step labelled *Health check*, network mode and Batocera reload); a gamelist changed since the scan asks for a new scan. Incomplete games can be ticked in the list, batch-scraped or bulk-edited.
- **Quarantine for unused media** (default): files move to `.gme-trash/<date>/` next to the gamelist (`downloaded_media` for ES-DE), sub-folders kept, with a `manifest.json`; hidden on Windows, skipped by every scan. *Quarantine* lists the batches: *Restore* puts each file back (never over a file that came back), *Empty* deletes them. The confirmation presents **permanent deletion** next to quarantine (danger style, warning with the file count and size); the Recycle Bin stays available too.
- **Return to the health check without scanning again**: opening a game from the report (or closing the dialog) keeps the last report for that gamelist. A *Back to the health check* button stays on the editor, and *Actions › Health check* reopens the cached report with its timestamp, filters and scroll position. If that game was saved (or the gamelist changed), only that game is rechecked (`POST /api/health/recheck`) and the report is marked as possibly stale; *Scan again* remains, and fixes still refuse a gamelist that changed since the scan (`scan_stale`). Switching system drops the cache.
- **Multi-system overview**: *Unused media* column and total (files waiting to be relinked are not counted), and a health check button per system.

### Changed

- The quarantine dialog of the health check also lists the batches of originals kept by the disk-space cleanup (kind and space saved); restoring one can change the gamelist (the games reload).
- Check media also looks in RetroBat's `downloaded_images` / `downloaded_videos` folders and ignores dot files and folders.

## [1.8.0] - 2026-11-28

Multi-level undo/redo, background scans with a progress bar and Stop, automatic updates of the Windows .exe (SHA-256 verified), and a 45-second demo in the README. Release notes: [docs/release-notes/RELEASE_NOTES_v1.8.0.md](docs/release-notes/RELEASE_NOTES_v1.8.0.md).

### Added

- **Multi-level Undo / Redo** (`gme/history.py`): ↶ / ↷ buttons in the top bar (their tooltip names the next step, e.g. *Undo: Saved: Sonic*), a history menu that lists the steps of the session (done, undone, what each one leaves on disk) and jumps to any of them or back to *Before these changes*, and `Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z` outside text fields (in an input, a text area or an editable area the browser's own undo of the typing stays). Up to 30 steps per open gamelist (8 gamelists remembered), each the file's bytes before and after, zlib-compressed and shared between neighbouring steps (160 MB at most per gamelist). One step per request (a bulk edit on 2,000 games is one step) and one per batch scrape (its per-game requests are merged). A new change drops the undone steps. Undo / Redo write atomically and only when the file is still exactly the version the step left: a gamelist changed outside GME resets the history (message, nothing overwritten; the dated backups stay). Refused while a batch scrape or multi-system actions run. Steps record what the XML cannot bring back: files sent to the Recycle Bin, files deleted, media files written; image edits are undone with their originals (that step cannot be redone). Restoring a backup is a step too. The toasts' **Undo** (Edit in bulk, solid images, image editor) now undoes their history step (and can be redone); with an older page they still restore the dated snapshot, which every bulk apply keeps making.
- **Background scans with progress and Stop** (`gme/jobs.py`): the solid images scan (preview and apply), the ROM check and the media check run as background jobs polled by the page, with a progress bar (moving stripe when the total is unknown, e.g. while reading ROM folders), *X / Y*, the item being read and **Stop**. The bar appears after 350 ms only. Scans only read: Stop changes nothing. Apply reuses the reviewed scan when the gamelist (session, date, size) and, for solid images, every image (date, size) are unchanged; else the server answers `409 scan_stale` and the page scans again for review. After a ROM / media check apply the report is scanned again with progress. Closing the dialog stops its scan. The DAT tool shows *file X / Y* next to the bytes while hashing.
- **Automatic updates of the Windows `.exe`** (`gme/updater.py`): at start-up (setting *Settings › General › Updates*, on by default) GME asks the GitHub Releases API of `Kraran/gamelist-media-editor`, without an account, at most once a day (`update_state.json`), with short timeouts and silently when offline; *Actions › Check for updates* and *Check now* in the settings always ask. Versions are compared as semver (pre-releases and drafts ignored). A newer release opens a dialog with its version, date, an excerpt of its notes and a link to them: *Update now*, *Later*, *Skip this version* (the start-up check stays quiet for a skipped version; a manual check still shows it). *Update now* runs as a background job with progress in MB and *Stop*: `SHA256SUMS.txt` then the release zip are downloaded only from `https://github.com/Kraran/gamelist-media-editor/releases/download/<tag>/`, every redirect must stay on HTTPS, the size must match, the zip's SHA-256 must match its line in `SHA256SUMS.txt` (missing file, missing line or mismatch: refused), and only `GamelistMediaEditor.exe` (root of the zip, must start with `MZ`) is extracted into `.gme-update/staging`; Stop or an error leaves nothing behind. GME then writes a PowerShell helper, starts it detached and exits; the helper waits for GME (and the PyInstaller launcher) to end, moves the current `.exe` to `.gme-update/previous`, moves the new one in place, starts it with the open gamelist and waits for `/api/session` to report the new version, else stops it and puts the previous `.exe` back (`.gme-update/update.log`). Only the `.exe` is replaced: settings, ScreenScraper and source keys, network credentials, recent lists, caches, backups and the app-window profile are other files. Refused during a batch scrape or multi-system actions. From source the dialog links to the release page. Routes `GET /api/update`, `POST /api/update/check`, `/ignore`, `/download`, `/apply`
- **Release workflow** (`.github/workflows/release.yml`, `tools/release_assets.py`): pushing a tag `vX.Y.Z` builds the `.exe`, checks the tag matches `gme/version.py`, and publishes `GamelistMediaEditor-Windows-vX.Y.Z.zip` with **`SHA256SUMS.txt`** on the release (created as a draft, published once both are attached); *Run workflow* with a tag re-attaches them to an existing release. The CI `.exe` job also swaps a running `.exe` with the helper on a fake install
- **45-second demo in the README**: an animated WebP (`docs/demo/demo.webp`, 1.2 MB, plays inline on GitHub) linking to the MP4 (`docs/demo/demo.mp4`); recorded with `tools/record_demo.py` (Playwright, a copy of a system folder, fake scraper, offline) and encoded with `tools/encode_demo.sh`

## [1.7.5] - 2026-11-23

Network shares for Batocera / Recalbox / RetroBat, full ES-DE support, fallback scrape sources (LaunchBox, TheGamesDB, IGDB), multi-system overview and actions, solid images, clear fields, loading spinners. Release notes: [docs/release-notes/RELEASE_NOTES_v1.7.5.md](docs/release-notes/RELEASE_NOTES_v1.7.5.md).

### Added

- **Network shares** (Batocera, Recalbox, a RetroBat PC): a gamelist and its media are opened and saved straight on the machine through its SMB share, no manual copy. Windows opens `\\host\share\…` paths natively; a mapped network drive (`Z:`) or an SMB mount on Linux / macOS (`cifs`, `smbfs`) is recognised too. *Gamelist…* has a **Network** block: **Search** probes `BATOCERA` and `RECALBOX` (their documented default share `\\HOST\share`) and a name or IP address typed by the user, in parallel and with short time limits (name lookup, then `.local`, SMB port 445, the `roms` folder, EmulationStation's web API on port 1234), and **Open roms** browses the machine; `\\HOST` alone lists its shares (Windows `NetShareEnum`, hidden `$` shares left out). **Enter** in the path field now browses a folder or a machine and opens a `.xml`. **Favourite** keeps the folder shown (local or network) as a shortcut (`network_places.json`, 20 at most). A share that asks for a user (Batocera with *Enforce security*: `root` and the password shown in its menu, Windows errors 5, 86, 1272, 1326…) shows a sign-in form (Windows `WNetAddConnection2`, no drive letter); *Remember on this PC* keeps the sign-in in `network_credentials.json` next to the app (git-ignored, never logged, never sent back to the page) and reconnects before the first access. A machine that is off is reported at once (*cannot be found on the network*) instead of freezing the app, a folder listing over the network is abandoned after 12 s with **Try again**, opening checks the share answers before switching gamelists, and recent network gamelists are listed without touching the network. Saves stay atomic over SMB (temporary file next to the gamelist, then rename). **Dated backups of a network gamelist are kept on this PC**, in `.gme-backups/network/<host>/<share>/<folders>/<xml>` next to the app (they must survive the machine being off or its card being wiped, restoring must not need the network, and 30 snapshots are not written over Wi-Fi to the console's card); `gamelist.xml.bak` stays next to the gamelist. A badge with the machine's name next to the system opens the **Machine on the network** dialog: EmulationStation's API status (`/caps`: answers, *Enable public web access* needed, or absent), **Reload the lists now** and **Reload … after each save** (one `GET :1234/reloadgames` a few seconds after the last save: the endpoint documented on wiki.batocera.org/es-webserver), with a warning that EmulationStation writes back, when it reloads or quits, the games it changed itself (Batocera re-reads the file and replaces only those). Recalbox documents no reload API (its interface restarts by itself when a gamelist changes from outside): the dialog says so. New module `gme/network.py`, routes `/api/network`, `/api/network/discover`, `/api/network/connect`, `/api/network/favorites`, `/api/network/settings`, `/api/network/api-status`, `/api/network/reload`; `/api/browse` returns `network` and network error codes (`net_unreachable` 503, `net_timeout` 504, `net_auth` 401, `net_windows_only`); `system.network` in `/api/games`, `/api/session` and `/api/open-gamelist`. Tests mock the network (fake EmulationStation server on 127.0.0.1); on Windows CI a real UNC path (`\\localhost\C$\…`) is browsed, opened and saved. Not done: no built-in SMB client off Windows (mount the share), no time limit in the multi-system overview on a network `roms` folder.
- **ES-DE support** (EmulationStation Desktop Edition, installer and Windows portable releases). A gamelist opened from `<ES-DE>/gamelists/<system>/gamelist.xml` (with `<ES-DE>/settings/es_settings.xml` next to it) switches GME to the ES-DE layout, shown by an *ES-DE* badge next to the system name; RetroBat, Batocera and Recalbox gamelists behave exactly as before. `ROMDirectory` (default `~/ROMs`) and `MediaDirectory` (default `<ES-DE>/downloaded_media`) are read from `es_settings.xml` (a file without a root element), with `~` and `%ESPATH%` expanded to the folder holding `<ES-DE>` (the home folder, or the portable folder with `portable.txt`), and a system path changed in `custom_systems/es_systems.xml` is followed. ROM paths resolve in `<ROMDirectory>/<system>` (ROM check, game deletion, DAT tool, ScreenScraper hashes). Media are found **by name**, as ES-DE does: `<media>/<system>/<type>/<ROM path minus extension>.<ext>`, sub-folders included (`Multidisk/Last Ninja 2/Last Ninja 2.mp4`), `.png` before `.jpg` before `.webp`. Folders ↔ fields: `screenshots` image, `titlescreens` titleshot, `covers` thumbnail, `3dboxes` boxart, `backcovers` boxback, `marquees` marquee, `physicalmedia` cartridge, `fanart`, `miximages` mix, `videos`, `manuals`. In memory each media found gets an `@media/<type>/<name>` value (served by `/media/` and `/api/thumb`, kept under the system's media folder), so the editor, the list, filters, statistics, the scrape dialog, batch scrapes, fallback sources and the multi-system actions work unchanged; these values are **never written**: saving strips them from the copy written to disk, and the file's own media tags (from another EmulationStation, ignored by ES-DE) are set aside and written back as they were. Unknown and ES-DE tags (`altemulator`, `sortname`, `playcount`, `<folder>`…) are kept. Adding or replacing a media (upload, URL, scrape, batch, Steam video, image editor) writes the file ES-DE looks for, and the same media under another extension goes to the Recycle Bin; removing a media (*Remove*, *Edit in bulk › Media*, *Solid images*) bins its file, the confirmation says so. The image editor always replaces the media (an `-edit` copy would be invisible to ES-DE). Media ES-DE has no folder for (wheel, map, bezel, music, Pad2Key) are not offered: no tile, no scrape row, no batch box, no statistics line, *–* in the overview. *Check media* scans the ES-DE type folders (not `custom/`) and never calls the media of a ROM present in the ROM folder an orphan, even when the gamelist does not list it (ES-DE shows it). Overview: the `ES-DE` folder, the portable folder, `settings/`, `es_settings.xml` or `gamelists/` open `<ES-DE>/gamelists` (its `CLEANUP` folder skipped), each system flagged *ES-DE*, counts from the ROM and media folders, cache refreshed when they change. The folder browser shows *ES-DE installation detected* with an *ES-DE overview* button and hides *Create a gamelist here*; opening `es_settings.xml` says where the gamelists are. ES-DE system names added to the ScreenScraper map (`astrocde`, `atarijaguarcd`, `cdimono1`, `cdtv`, `megacdjp`, `megadrivejp`, `moto`, `naomigd`, `neogeocdjp`, `saturnjp`, `sega32xjp`, `sega32xna`, `sg-1000`, `snesna`, `stv`, `tg-cd`, `to8`, `videopac`, `windows3x`, `windows9x`). New module `gme/esde.py`; `/api/games`, `/api/session` and `/api/open-gamelist` return `system.profile`, `/api/browse` returns `esde`. Not done: renaming a ROM does not rename its media; ES-DE systems without a gamelist are not listed in the overview.

- **Fallback scrape sources** (*Settings › Fallback sources*): **LaunchBox Games Database**, **TheGamesDB** and **IGDB** fill what ScreenScraper does not have — an unknown game, a missing field or media — or take over when its quota is reached. Everything is off until the user ticks a source. A chain order (ScreenScraper first by default, ↑/↓ per source) decides which source wins each field, and a field × source grid says what each one may fill (the name is off by default). Works for the single game scrape, the batch scrape and the multi-system actions. *ScreenScraper quota reached: carry on with the fallback sources* (on by default when a source is active): ScreenScraper's gate refuses every request before it is sent, its cached answers are still used, and the batch / multi-system run goes on with the other sources instead of stopping; unticked, a quota stops it as before. Nothing found anywhere is a plain *not found* that never stops a batch; a ScreenScraper candidate list is still left to the user. The scrape window shows a chip with the source of each field that does not come from ScreenScraper and *completed by …* / *found by …, not on ScreenScraper* in its header.
  - **LaunchBox**: no key. Its public database (`Metadata.zip`, about 110 MB, rebuilt daily and free for any application to use) is downloaded on demand at most once a day, indexed into SQLite in `cache/launchbox/` (only GME's platforms and the image kinds used, ~250 MB) and the archive deleted; lookups are local (name, alternate names, close spelling, on the system's platform). Images from `images.launchbox-app.com`, best region first from the preferred region: gameplay screenshot → image, title screen → titleshot, box front → thumbnail, 3D box → boxart, box back → boxback, clear logo → marquee / wheel, cart / disc → support, fanart. Overview, date, developer, publisher, genres, max players, community rating.
  - **TheGamesDB**: the user's own API key (requested on the TheGamesDB forum). ROM CRC first, then the name, on the system's platform; images only when a media is still missing; genre / developer / publisher names from their lists (cached). One request at a time, one per second; the monthly allowance given in each answer is followed and the source pauses at zero until it renews. *Test* uses `/v1/API/Limit` (free) and shows what is left.
  - **IGDB**: the user's own Twitch application (Client ID + Client Secret, non-commercial use). One `/v4/games` query per game (name on the platform) with cover → thumbnail, screenshot → image, artwork → fanart, summary, date, genres, developer, publisher, rating; app access token in memory only, renewed once on a 401; one request at a time, 0.3 s apart (IGDB allows 4/s).
  - TheGamesDB and IGDB answers are cached on disk (`cache/sources-api/`, the ScreenScraper cache duration, empty answers one day, errors never). Keys are stored only in `sources_config.json` next to the app (gitignored), never sent back to the interface (only *saved* flags), removed from cache keys and from every error or log line. Platform ids of the three sources for 135 ScreenScraper systems (`gme/scrapers/platforms.py`). New modules `gme/scrapers/fallback.py`, `sources.py`, `launchbox.py`, `tgdb.py`, `igdb.py`, `platforms.py`; routes `GET/POST /api/sources/config`, `POST /api/sources/test/<source>`, `GET /api/sources/launchbox`, `POST /api/sources/launchbox/update`. Texts of these sources are in English; their images belong to their authors (personal use).

- **Multi-system overview** (*Gamelist… › Multi-system view…*): opens a whole `roms` folder — RetroBat `roms`, Batocera `/userdata/roms`, Recalbox `/recalbox/share/roms`, the folder above it, or one of its systems — and lists every system folder (a `gamelist.xml` or ROM files; `bios`, `saves`, media folders… skipped) with its friendly name (110 common folders). Per system: games, ROMs missing on disk, ROM files not in the gamelist, share of games with image / thumbnail / marquee / wheel / video present (tooltip: present, broken links, missing), games without description, genre or date; totals for the collection; every column sorts both ways. A click opens the system in the editor (unsaved changes are asked first); the new ▾ switcher next to the system name goes to another system of the folder or back to the overview, and comes back after a restart when the open gamelist is in a recent roms folder. A folder without a gamelist offers *Create a gamelist…*, an unreadable one is flagged. The scan runs in the background on 4 threads (one directory listing per folder instead of one `stat` per file), shows a progress bar with *Stop* and the spinner, and is kept in memory per system until its `gamelist.xml` or media folders change (*Refresh* reads everything again). Read only: nothing is written. The last 6 roms folders are listed in the *Gamelist…* dialog (`recent_roms_roots.json` next to the app). New module `gme/overview.py`, routes `POST /api/overview/scan`, `GET /api/overview`, `POST /api/overview/stop`, `GET /api/overview/systems`, `GET /api/overview/recent`, `POST /api/overview/recent/forget`.

- **Actions on several systems** (overview › tick systems › *Actions on ticked systems…*): a checkbox per system with a gamelist (and *tick all*), then one dialog to choose the operations run **one system at a time**, in this order: *Check ROMs* (add the ROMs missing from the gamelist; remove the entries without a ROM, off by default, never when more than half is missing; their unused media to the Recycle Bin, opt-in), *Check media* (remove links to missing files; unused media to the Recycle Bin, opt-in, never when more than half looks unused), *Solid images* (fields to check; files to the Recycle Bin, opt-in), *Clear fields* (the tags of *Edit in bulk › Clear fields*) and *Scrape* with each system's source (*Complete*: only the games missing a ticked field, or *Replace*: every game; the batch window's media and info fields). Each operation goes through the very route of its single-system tool (same checks, dated backup before each change, Recycle Bin rules). ScreenScraper goes through the shared limiter: never more requests at once than the account's `maxthreads`, its requests per minute, and the daily quota is checked before every system; a quota, a ban or a blocked source stops the **whole** run with the reason, the systems left are marked *not processed* (the stopped system's batch can be resumed from the editor). A system whose scrape batch is still unfinished is skipped rather than replaced. Progress bar with the system, the step and the game count, *Stop* after the step in progress, then a report per system and operation (added / removed, links removed, files deleted, tags removed, games updated / uncertain / errors, backups) and *Back to the overview*. Any file deletion needs its own box **and** a red confirmation listing it (the server refuses it without `confirm_delete`). One system failing (unreadable gamelist…) does not stop the others. The gamelist open before is opened again at the end (none if none was). New module `gme/multibatch.py`, routes `POST /api/multibatch`, `GET /api/multibatch`, `POST /api/multibatch/stop`.

- **Clear fields** (*Edit in bulk* › *Clear fields*): removes whole tags from the ticked games, the games shown or the whole gamelist: genre, developer, publisher, date, rating, players, language, region, family, arcade system, description, favorite / hidden / kids, and, when some game has them, `<sortname>`, `<playcount>`, `<lastplayed>`, `<gametime>`, `<genreid>`, `<md5>`, `<crc32>`, `<cheevosId>`, `<cheevosHash>`. Each tag shows how many games of the scope have it; the element goes, empty ones included, never an empty tag left. Same preview, dated backup and *Undo* as the other bulk operations, plus a confirmation naming the fields and the number of games. `<name>`, `<path>` and media tags are not offered (media have the *Media* tab). New operation `clear_fields` of `/api/bulk` and route `POST /api/bulk/fields` (counts per tag).
- **Solid images** (*Edit in bulk* › *Solid images*): finds the image media (image, title screen, marquee, wheel, boxart, box back, cartridge, fanart, mix, map, thumbnail, bezel; tick which) of the ticked games, the games shown or the whole gamelist that are a single colour or fully transparent, with the rule the scrapes already use: on a 64 px copy (averaging removes JPEG noise) every channel, alpha included, varies by at most 10 / 255, or nothing is visible. The preview shows the thumbnail, the colour (`#rrggbb` or *transparent*), the file and its size; *Apply* (confirmed) removes the tags after a dated backup, with *Undo*. *Also delete the files from disk*, off by default, sends the files to the Recycle Bin, only when they are inside the gamelist folder and no other tag of any game (another game, another media, a `<path>`) points to them; the others are kept and listed, ROMs are never deleted. Its confirmation says that *Undo* restores the gamelist but not the files. Results are cached by file date and size and decoded on 4 threads (JPEG at a reduced size). New routes `POST /api/solid-images/preview` and `POST /api/solid-images`.
- **Loading spinner wherever the app makes you wait**: one shared ring (the ScreenScraper overlay's, now `.spinner`) appears after 200 ms, so quick actions do not flicker, and is always removed when the request ends, errors included. A small ring in the status bar turns while any server request runs (`role="status"`, label *Loading…* in the 13 languages, `aria-busy` on the bar). The button that started a slow action is disabled while it runs (no double submit), its icon replaced by the ring: *Reload*, *Save*, *Open* (gamelist), *Preview* / *Apply* of *Edit in bulk* (solid images scan included), *Apply* of the ROM / media checks, new gamelist *Preview* / *Create*, DAT *Compare* / *Export*, image editor *Save*, *Create a backup* / *Restore*, the *Actions* menu during CSV export, manual backup, arcade system fill and backup list, the game menu while deleting a game. Panels show a ring with a text while they fill: folder browser, solid images scan, ROM / media check scan, *Clear fields* counts, DAT info, statistics, DAT report, new gamelist preview, the media tile during an upload; the image editor *Computing preview…* chip and the DAT progress bar get the ring too. Respects *reduced motion* (slower turn).

### Fixed

- DAT tool: while a load or comparison runs, the report is marked `aria-busy="true"` (it was an empty, i.e. false, `aria-busy`).

### Removed

- **Actions › Remove all `<region>` tags** and its route `POST /api/purge-regions`: *Edit in bulk* › *Clear fields* › *Region* on the whole gamelist does the same, with a preview, a dated backup and *Undo*.

## [1.7.0] - 2026-11-23

Parallel ScreenScraper batch scrape within the account's `maxthreads`, answer cache, media type per media (wheel, titleshot, music), edit in bulk with preview and undo, DAT tool, new gamelist from a ROM folder, built-in image editor, resizable game list, more filters and CSV export. Release notes: [docs/release-notes/RELEASE_NOTES_v1.7.0.md](docs/release-notes/RELEASE_NOTES_v1.7.0.md).

### Added

**ScreenScraper and scraping**

- **Parallel ScreenScraper batch scrape**: with a member login, the batch looks up and downloads several games at once, up to the `maxthreads` ScreenScraper reports for the account (1 without a login, or until ScreenScraper has answered). The limit is re-read from every answer (`response.ssuser`), and results are still applied, written to `gamelist.xml` and checkpointed one game at a time in list order, so resume, retry and the journal work as before. *Stop* stops every worker at once (a request already sent finishes; the game in progress is checkpointed only if it completed). The progress shows `Threads: 2/4` and the requests used today against the daily quota.
- **ScreenScraper limits shared by the whole app** (`gme/scrapers/ss_limits.py`): every ScreenScraper request — API calls, media downloads (`mediaJeu.php` / `mediaVideoJeu.php`, Pad2Key), previews, single-game scrapes, one or two batches — takes one slot of a single process-wide semaphore sized to `maxthreads`, and starts under one shared limiter: evenly spaced, at most `maxrequestspermin` (minus a 10 % margin) in any 60 seconds; unknown limit: one request every 1.1 s as before. Nothing is sent once `requeststoday` reaches `maxrequestsperday` or `requestskotoday` reaches `maxrequestskoperday`. HTTP 429 drops to 1 thread for 2 minutes and retries the request twice (3 s, 10 s); HTTP 430/431 (daily quotas), 423 (API closed), 426 (software refused) and 401 (server saturated) stop the batch with an explicit reason and refuse further requests locally for a while (30 min, 30 min, 10 min, 1 h, 2 min) instead of sending them.
- **Threads setting** (Settings › ScreenScraper): *Auto* (the account's `maxthreads`) or 1–16. It can only lower the number ScreenScraper allows; the server clamps it. The hint shows the account's maximum once known. Arcade Database and Steam keep their single, spaced requests.
- **ScreenScraper answer cache**: game lookups (`jeuInfos.php`, `jeuRecherche.php`) are kept on disk in `cache/ss-api/` (one gzip JSON file per answer, named by a SHA-256 of the endpoint and the search parameters; login, password and software credentials are never part of the key or the file, and the account block `ssuser` is not stored). A cached answer is returned without taking a thread slot, without waiting for the rate limiter and without counting against the daily quota; only real requests go through the shared ScreenScraper limits. Answers are kept 30 days by default; *Game not found* and empty searches only 1 day; errors (429/430/431/423/426/401, server and network errors) are never cached. Expired files are removed at startup. Settings › ScreenScraper: *Keep ScreenScraper answers in a cache* (on by default), *Keep for* (7 days – 1 year) and *Empty the cache* with the number of answers and their size. The scrape window says when its result came from the cache and offers *Refresh from ScreenScraper*; the batch window has *Ignore the ScreenScraper cache*. Media files are not part of this cache. New routes `GET /api/ss/cache` and `POST /api/ss/cache/clear`.
- **ScreenScraper media per type** (new tab *Settings › ScreenScraper media*): one row per media with a box to turn it on or off, the ScreenScraper type and the region tried first (*Auto* = the preferred region; the other regions still follow when the game has none in that one). Types offered: image `ss`, `sstitle`, `mixrbv1`, `mixrbv2`, `box-2D`, `box-3D`; titleshot `sstitle`, `ss`; thumbnail `box-2D`, `box-3D`, `ss`, `mixrbv1`, `mixrbv2`; marquee `wheel-hd`, `wheel`, `marquee`, `screenmarquee`, `screenmarqueesmall`; wheel `wheel`, `wheel-hd`, `wheel-carbon`, `wheel-steel`; boxart `box-3D`, `box-2D`; cartridge `support-2D`, `support-texture`; mix `mixrbv2`, `mixrbv1`; bezel `bezel-16-9`, `bezel-4-3`; video `video-normalized`, `video` (boxback, fanart, maps and manual have a single type). Only the chosen type is requested, never another kind of artwork. A media turned off is not proposed by ScreenScraper (no row in the scrape window, nothing in batch scrapes). Defaults are exactly what earlier versions asked for, and the former *Image / Boxart / Mix* choices are kept; the new wheel and titleshot are off by default, so an update downloads nothing new. Saved in `screenscraper_config.json` (`media_types`, `media_enabled`, `media_regions`).
- **Wheel, titleshot and music media**: edited like the other media (tile in the gallery, drag-and-drop, file picker, clear, required media, *Next incomplete*, CSV export, batch scrape fields), written to the Batocera / RetroBat tags `<wheel>`, `<titleshot>` and `<music>` (Recalbox and plain EmulationStation ignore them). Wheel and titleshot are scraped from ScreenScraper into `images/<rom>-wheel.png` and `images/<rom>-titleshot.png`, through the same thread, rate and quota limits as every other download. Music goes to `music/<rom>-music.<ext>` (MP3, OGG, WAV or FLAC, recognised by their content) and the tile has an audio player with the duration; ScreenScraper has no music for games, so music is added by hand only. *Check media* also scans the `music/` folder.
- **Downloaded image check** at scrape time (single and batch, all sources): an image that Pillow cannot decode (corrupt, truncated, an HTML error page), smaller than 16 px on a side or 32×32 px in area, or of a single colour / fully transparent is not written, the game keeps its previous file, and the field is reported as failed (*image: single-colour or empty image, not saved*) in the scrape toast and the batch report, where *Retry failures* can try it again. Thresholds are constants in `gme/media.py`; videos, manuals and images dropped by hand are not checked.
- **Resume batch scrapes**: the plan, chosen fields and results are kept on disk for each gamelist. The *Last batch* button below the game list reopens its report; *Resume* continues the remaining games after a stop, page reload or app restart. A game checkpoints on the server before its response is sent, and repeated requests cannot accidentally advance the next game. Only one window controls a resumed lot at a time.
- **Retry failures** in a completed batch report: retries only failed games and failed fields of partial updates, including in *Replace all* mode. Successfully written fields are not selected again. A fresh XML backup is made before retrying.

**Images**

- **Image editor** (new button on every image tile: image, thumbnail, marquee, wheel, titleshot, boxart, boxback, cartridge, mix, fanart, map, bezel; not videos, manuals or music): the original with a crop rectangle (drawn and moved with the mouse, free or at 1:1, 4:3, 3:4, 16:9, 9:16, 2:1, 3:1 or the original proportions, which follow a quarter turn) and the result side by side over a checkerboard, with size, format and weight. Tools: rotate left / right, flip horizontally / vertically, **transparent background** (*From the edges*: the area of the corner colour, or a chosen colour, touching the edges, so the inside of a logo stays opaque; *This colour everywhere*; tolerance 0–100), **auto-trim** of transparent or single-colour borders, **maximum width / height** keeping the proportions (no enlarging unless asked), **format** unchanged / PNG / JPG / WebP (when Pillow supports it) with quality, and the background colour a JPG gets for transparent pixels (a warning says the transparency will be lost). The preview is rendered on the server by Pillow (on a copy reduced to 1024 px for large images, then the size is shown as approximate) and writes nothing; *Save* is disabled until a preview is shown, and when the result would be fully transparent. *Save* either **replaces the file**, after a copy of the original in `.gme-backups/<gamelist>/media/<id>/` (a new format writes `name.<ext>`, the gamelist path is updated after a dated backup and the old file goes to the Recycle Bin like any replaced media), or writes a **new file** `name-edit.<ext>` next to it and points the tag at it (the original stays). A file another media tag also uses (e.g. the marquee and wheel of the same file) is never overwritten: the edit goes to a new file and the toast says so. The toast's **Undo** puts the original files back, removes the new ones and restores the gamelist snapshot when the path changed; the last 20 edits can be undone. A palette PNG that is only cropped, rotated or made transparent stays a palette PNG (no size increase). New module `gme/imageedit.py` and routes `POST /api/image-edit/<index>/<field>/preview`, `POST /api/image-edit/<index>/<field>`, `POST /api/image-edit/undo`.
- **Edit in bulk › Images**: for one image media of the chosen games, auto-trim, maximum width / height (optionally enlarging) and/or conversion to PNG / JPG / WebP with a quality. *Preview* computes the first 40 images (before → after: size, format, weight) and counts the games without this media; images the operation would not change are skipped. *Apply* keeps a copy of every original, updates the gamelist paths whose extension changed (one dated backup, one write) and offers *Undo*. ROM files are never touched. New routes `POST /api/image-edit/batch/preview` and `POST /api/image-edit/batch`.

**Edit in bulk and backups**

- **Edit in bulk** (Actions › *Edit in bulk*, or the pencil of the selection bar): applies one operation to the ticked games, the games shown (search and filters applied) or the whole gamelist. Tabs: *Field* (genre, developer, publisher, release date as `YYYY` / `YYYY-MM` / `YYYY-MM-DD`, rating, players, language, region, family, arcade system, favorite / hidden / kids; an empty value removes the tag), *Find / replace* (name, description, one text field or all of them; plain text or Python regular expression with `\1` groups; case-insensitive unless *Match case*; a name never becomes empty, an empty description is removed), *Names* (the name becomes the ROM file name without extension, optionally without `(…)` / `[…]` tags such as `(Europe)` or `[!]`) and *Media* (removes media tags, the files stay on disk). *Preview* lists every change as before → after (first 300 rows) and changes nothing; *Apply* stays disabled until a preview found changes, and any edit of the form drops the preview. Applying makes a dated backup (Actions › Backups) and writes `gamelist.xml` once; the toast offers *Undo* for 15 s, which restores that backup. The window refuses to open while the open game has unsaved changes. New routes `POST /api/bulk/preview` and `POST /api/bulk`.
- **Remove many games** (*Edit in bulk* › *Remove*): a preview lists the games, then a confirmation removes their entries from `gamelist.xml` after a dated backup (*Undo* in the toast). *Also send their media to the Recycle Bin* is off by default; when ticked, only media files no other remaining game uses, inside the gamelist folder, go to the Recycle Bin (listed with their size beforehand). ROM files are never deleted, even when a media tag points to one. New routes `POST /api/bulk-delete/preview` and `POST /api/bulk-delete`.
- **Backups and restoration** (Actions): each manual or bulk-operation backup also keeps a dated copy next to the gamelist, under `.gme-backups/<XML filename>/` (latest 30). The existing `.bak` is preserved on first use and the compatible `.bak` copy continues to be updated. Restore confirms the selected date, keeps a snapshot of the current XML first, and invalidates older tabs. Only the XML is restored: ROMs and media are not backed up or recovered by this feature.

**DAT tool and new gamelists**

- **DAT tool** (Actions › *DAT tool*): load a DAT you have, Logiqx XML (No-Intro, Redump, FBNeo…), MAME `-listxml` or ClrMamePro text, by picking the file, typing its path or with *Use the mame.xml found* near the gamelist. Nothing is bundled. The file is parsed in the background (a full MAME listxml streams with `iterparse`); devices are skipped. *Compare* matches each ROM file of the system (same scan as *Check ROMs*: media folders, disc tracks and CHD folders are not games) by name: its stem is a game name (`pacman.zip`, `Tetris (World).zip`) or its file name a ROM name. Hashing is opt-in: *Name + CRC32* reads the CRC of zip members from the zip index (nothing decompressed) and reads other files in full, *Name + CRC32 + SHA1* reads everything; it runs in the background with progress and *Stop*. Report: *OK*, *Misnamed* (content matches a DAT game under another name), *Bad dump* (content differs, or the DAT marks the dump as bad), *Incomplete* (romset missing required ROMs; merged ROMs of split sets are not required), *Unknown*, *Missing* (in the DAT, no file), with clone / BIOS / not playable / CHD missing / not checked (7z, rar, folders) flags. The counters filter the rows; *Hide clones* and *Hide BIOS* filter the counts too; *Export (CSV)* gives the whole filtered report. The tool only reads: ROM files are never renamed, moved or deleted. New module `gme/datfile.py` and routes `GET /api/dat`, `POST /api/dat/load`, `POST /api/dat/compare`, `POST /api/dat/stop`, `GET /api/dat/report`.
- **Names from a DAT or a MAME list** (*Edit in bulk* › *Names* › *From a DAT or a MAME list*, or *Names from the DAT…* in the DAT tool): each recognised game takes the description the DAT gives (`pacman.zip` → `Pac-Man (Midway)`), optionally without its `(…)` / `[…]` tags; games recognised by content in the last comparison are included, unknown games keep their name. Same preview, dated backup and *Undo* as the other bulk operations (new operation `dat_name` of `/api/bulk`). The DAT can be loaded from this tab too.
- **New gamelist from a ROM folder** (*Gamelist…* › *Create a gamelist here…*, shown when the folder browsed has no `gamelist.xml`): lists the ROMs with the extensions usual for the system the folder name gives (78 system folders, editable; every known ROM extension otherwise), skipping media folders, and previews the `<path>` / `<name>` entries (name from the file, optionally without tags). *Create* writes `gamelist.xml` and opens it. An existing `gamelist.xml` is never replaced: for such a folder the button becomes *Add the missing ROMs…*, which opens it and runs *Check ROMs* (preview, backup). ROM files are never opened (except `.cue` / `.gdi` / `.m3u`), moved or renamed. New routes `POST /api/new-gamelist/preview` and `POST /api/new-gamelist`; `/api/browse` tells whether the folder has a `gamelist.xml`.

**Game list**

- **Resizable game list**: drag the right edge of the list to show long game names in full. The media tiles and the stage shrink in real time to make room (the tiles keep their shape and get smaller before a column is dropped); the editor always keeps at least 600 px and the list at least 260 px, also when the window is made smaller. The edge also works with touch and pen, with the arrow keys once focused (`Shift`: bigger steps, `Home` / `End`: narrowest / widest), `Esc` cancels a drag and a double-click returns to the default width. The width is kept in `ui_settings.json` and applied before the page is drawn. Hovering a name in the list shows it in full.
- **Genre and favorite / hidden / kids filters** below the media filter: the genre menu lists the main genres of the gamelist (the part before ` / `, case-insensitive) plus *No genre*; the second menu shows *Favorites*, *Hidden*, *Not hidden* or *For kids*. Each menu counts the games its options would show with the search and the other filters; an active filter is outlined, and the three combine with the search, *Next incomplete*, the batch scrape and the CSV export.
- **Search in every field**: the toggle at the end of the search box also searches genre, developer, publisher, family, players, language, region, date, arcade system and rating (the description is not part of the list and is not searched). Off by default, so name and ROM path searches stay as fast as before on very large lists; the choice is kept in `ui_settings.json` (`search_all_fields`).
- **Column filter**: the sliders button next to the media filter opens a row with a column (name, ROM path, genre, developer, publisher, date, players, rating, language, region, family, arcade system, or a media), a condition (*contains*, *does not contain*, *starts with*, *ends with*, *equals*, *is empty*, *is not empty*, case-insensitive) and a value. It combines with the search and the media, genre and flag filters, and their counts follow it.
- **Tick every game shown**: `Ctrl+A` in the list (not in a text field) or the new button next to the filters ticks the games the list shows.
- **Copy the ROM paths of the ticked games**: a button in the selection bar and an item in the game ⋯ menu copy their full paths, one per line, in the order of the list.
- **Export the list (CSV)** (Actions): the games shown in the list (search and filters applied), in its order, as `gamelist-<system>-<date>.csv`, UTF-8 with BOM for Excel, `;` separator (`,` in English). Columns: `path`, `name`, `genre`, `releasedate` (as `YYYY-MM-DD`), `developer`, `publisher`, `players`, `rating`, `favorite`, `hidden`, `kidgame`, `region`, `lang`, `media` (media tags filled), `required_media` (e.g. `3/4`) and `missing_required`. Cells starting with `=`, `+`, `-` or `@` are prefixed with `'` so a spreadsheet never runs them as formulas. New route `POST /api/export-csv` (same local-only checks as the other routes).
- **Statistics** (Actions › *Statistics*): number of games, scraped (a description or a media file present), complete (every required media of the system present), with description, rated, dated, favorites, hidden, played with plays and play time; per media the games where it is present, broken (tag but no file) or missing, with *Show* to filter the list on the games missing it; the main genres. New route `GET /api/stats`.

### Changed
- Batch checkpoints append small result records rather than rewriting the complete game plan after each game. Saved reports omit scraper URLs and credentials. A truncated final checkpoint after a crash is ignored and repaired when processing resumes; the interrupted game may be checked again.

### Fixed
- Gamelist operations now keep the same file and media folder from lookup through saving. Opening another gamelist waits for the operation to finish; requests from an older tab or batch are refused after the active gamelist changes, including when the ROM paths match.
- A file that remains locked after the save retries is left intact: the app reports the failed save instead of truncating and rewriting the original. Failed XML writes also discard the modified cache. Local media uploads use atomic writes.
- Typing while a save is pending remains marked as unsaved. An upload or media removal finishing after another game was selected updates its original game, without changing the new game's gallery.
- Returning to a game whose description was already loaded no longer leaves it read-only while another game's request is pending; refreshing the list preserves an unsaved description.
- Batch reports and their exports now show every download error for partially updated games, with an explicit warning instead of silently counting the game as a complete success. A batch stops if another tab changes the active gamelist, and its export keeps the original gamelist path.

## [1.6.0] - 2026-11-15

Batch scrape (ticked games or the games shown), light theme, every interface text translated in the 13 languages. Release notes: [docs/release-notes/RELEASE_NOTES_v1.6.0.md](docs/release-notes/RELEASE_NOTES_v1.6.0.md).

### Added
- **Light theme** (Settings › General): *Dark* (default), *Light* or *System*, which follows the light or dark setting of Windows, even while the app is open. Kept in `ui_settings.json` and applied before the page is drawn (no dark flash); the light colors keep the contrasts of the dark theme (text 4.5:1, outlines 3:1)
- **Batch scrape** (Actions › *Scrape in batch*, or *Scrape…* in the selection bar): scrapes the ticked games, or else every game shown in the list (search and filter, e.g. *Required media missing*), one after the other with the source of the system. Choose *Fill gaps* (only empty fields) or *Replace all*, and which media and information to write (the name and Pad2Key are off by default); a `.bak` is made first. A progress bar shows each game, *Stop* ends after the game in progress, and the report lists the games updated (with their fields), the **uncertain** ones (the source offers several games: nothing is written, *Choose…* opens the game's scrape to pick it), the errors, and can be exported. A refused ScreenScraper (quota, login, API closed) or a stopped server ends the run instead of failing every game
- **Tick games in the list** for the batch scrape: the box on a row's thumbnail, `Ctrl`+click, or `X` for the open game; `Shift`+click ticks every game shown in between; `Esc` unticks all. The ticks survive a reload of the list
- ScreenScraper answers that will not change with another game (quota, login, API closed) come back as `source_blocked` (HTTP 503) instead of "not found"

### Changed
- Removed the per-field routes `/api/name`, `/api/desc` and `/api/meta`, unused by the interface since 1.4.0 (`POST /api/game/<index>` saves any field in one write)
- Code clean-up: dead code and styles removed, outdated comments rewritten, early functions re-indented, one list of "come back later" messages for the error toasts and the batch scrape

### Fixed
- **About 270 texts were still in English** in the other languages (arcade systems menu and dialog, Steam messages, *Open gamelist* dialog, rating errors, `mame.xml` messages…); they are translated, and 16 texts no longer used are removed
- ScreenScraper and Arcade Database network errors (no answer in time, network down, unexpected answer) were always shown in French; the system tooltip said "dossier" in every language
- "Label: value" in error messages and exported reports used the French spacing (`Label : value`) in every language
- *About* used *vous* in French while the rest of the interface uses *tu*

## [1.5.0] - 2026-11-14

Check ROMs and Check media, required media per system, safer deletions (Recycle Bin, files shared between games kept), settings kept next to the app. Release notes: [docs/release-notes/RELEASE_NOTES_v1.5.0.md](docs/release-notes/RELEASE_NOTES_v1.5.0.md).

### Added
- **Required media per system** (Settings › Required media, or *Required media…* above a game's missing media): the media a game must have to be complete, by default image, video, marquee and box art (no box on arcade systems). The list count (`3/4`), the *Required media missing* filter and *Next incomplete* use them; a game's missing required media come first, the others under *Optional*. Each system keeps its own choice; the other customized systems are listed with a way back to the default
- **Thumbnail and Bezel in the editor**: the `<thumbnail>` and `<bezel>` tags written by the scrape can now be seen, replaced, removed and filtered like the other media
- **Scrape comparison**: *Media* / *Information* shortcuts jump to each section, and the bottom fades out while there is more below (the information was often hidden under the media)
- **Check media** (Actions menu): compares the media folders of the gamelist (`images/`, `videos/`, `manuals/` and their sub-folders) with what the games use, and reports the **unused media** (with a thumbnail, the size to free, a warning and nothing ticked when more than half look unused, e.g. a folder shared with another gamelist) and the **links to missing media** (a tag pointing to a file that is gone). *Clean up* moves the ticked files to the **Recycle Bin** (recoverable; or deletes them if unticked) and removes the ticked broken tags, `.bak` first. A file used by any tag of any game is never offered, Batocera tags (`<titleshot>`, `<wheel>`…) included; the server re-scans before deleting. *Export the report* saves it as text
- Check ROMs and Check media share one report dialog
- **Check ROMs** (Actions menu): compares the gamelist with the files of its folder and reports the ROMs missing from the gamelist, the entries whose ROM is gone and the games listed twice. Tick what to change, then *Update the gamelist*: missing ROMs are added (named after the file, ready to scrape), dead entries removed (optionally with their media, unless another game uses them), duplicates merged into the most complete entry. A `.bak` backup is made first (on by default); nothing is ticked when more than half of the games lack their ROM (wrong folder, disconnected drive). *Export the report* saves it as a text file. Media folders are skipped, disc tracks listed in a `.cue` / `.gdi` / `.m3u` are not counted as games, a folder named like `Game.ps3` is one game, a folder named like a ROM beside it (`kinst/` next to `kinst.zip`) holds that game's data; on arcade systems (MAME, FBNeo, Naomi…) `.chd` disks are never games; 30,000 files are checked in under a second

### Changed
- The **language**, the **scrape sources** and the required media are kept by the server in `ui_settings.json` next to the app, not in the browser storage of the app window, which could lose them (the choices of older versions are moved over once)
- **ScreenScraper settings** are saved as soon as they change, like the language; the *Save* button is gone
- **Preferred ScreenScraper region**: 24 regions (Germany, Spain, Italy, UK, Brazil, Korea…) instead of 5, named in the interface language

### Fixed
- **Tab left the open dialog** and moved through the page behind it; it now cycles inside the dialog
- **Enter in the scrape comparison** only applied when the *Apply* button had the focus, not after ticking a card or a row, although the shortcut list said so
- **About** did not mention the Steam source
- **Enter on *Cancel* confirmed the action** in every confirmation dialog (purge of `<region>`, deletion…), and Enter on *Don't save* saved. Enter now presses the focused button; a dialog that deletes something opens with the focus on *Cancel* and is only confirmed by its button
- **Replacing a media could delete another game's file**: the previous file was deleted for good even when another game (or another tag of the same game) pointed to it, e.g. a box art shared by a clone. It now goes to the Recycle Bin, and only if no other tag uses it; a new file whose name is already used by another tag gets another name (`…-image-2.png`) instead of overwriting it. Same for the scrape and Steam trailers
- **Delete this game** deleted every file of the game for good, files used by other games included, and its dialog listed fewer files than it deleted. The dialog now lists exactly what goes (the ROM with its `.cue` / `.gdi` / `.m3u` tracks and discs, the folder named like the ROM, the `.keys` file, the media) and what is kept because another game uses it (shared box art, ROM listed twice); everything goes to the Recycle Bin unless unticked. If the ROM cannot be deleted, nothing changes. Check ROMs also sends the media of removed entries to the Recycle Bin
- **A replaced picture still showed the old one** (gallery, list thumbnail) when the new file had the same name, until the app was restarted
- **Purge `<region>`**: the open game and the list kept showing the regions until reload
- **Media gallery: images were cut** when their shape differed from the usual one for their field (a round logo as marquee, a tall cabinet photo as boxart). Each tile now takes the shape of its image or video once loaded (between very tall and 4:1 wide) and the media always fits whole in its frame; the manual tile is no longer a tall empty box
- **Recent gamelists** (Open gamelist dialog): clicking a recent file only copied its path into the field, and long paths were cut at the end, so several recent files looked identical. A click now opens the file; each entry shows its system folder first and its path cut at the start; the file already open is not listed; a recent file that no longer exists is marked, removed when you try to open it, and any entry can be removed (×)
- **Recent gamelists were not remembered**: the list lived in the browser storage of the app window, which *Quit* stopped too abruptly to save it. The server now keeps the list in `recent_gamelists.json` next to the `.exe` / `app.py` (the 10 most recent are shown; the list of older versions is imported once). *Quit* also lets the app window close normally before stopping it, so the language and scrape-source choices are saved too

## [1.4.0] - 2026-10-24

New interface (dark theme), one Scrape button with a comparison before applying, much faster with large gamelists, safety fixes. Release notes: [docs/release-notes/RELEASE_NOTES_v1.4.0.md](docs/release-notes/RELEASE_NOTES_v1.4.0.md).

### Added
- **Settings** dialog (app bar, gear): General (language, applied at once), ScreenScraper (member login, region, media types, test), Scrape sources (the per-system choices made in the Scrape menu, with a way back to automatic), Keyboard shortcuts. Replaces the Tools dialog
- **Actions** menu (app bar ⋯) for the whole gamelist: `.bak` backup, arcade system names from `mame.xml`, purge `<region>`; disabled while no gamelist is open
- Game **⋯ menu**: *Copy the ROM path* and *Delete this game…* (moved out of the header, where it sat next to Scrape)
- **Next incomplete** button and `N`: next game in the list that is missing media, or that matches the media filter when one is set; wraps around, says so when none is left
- **Keyboard shortcuts**: `J`/`K` next/previous game, `N` next incomplete, `S` scrape, `?` shortcut list (`Ctrl+S`, `Ctrl+F` and `/` as before). Letters do nothing while typing in a field; the status bar shows them
- Menus work with the keyboard (arrows, Home/End, Enter, Escape) and close on a click outside
- **One "Scrape" button**: the source is picked for the system (Arcade Database for MAME, FBNeo, Neo-Geo, CPS, Naomi…; Steam for the `steam` folder; ScreenScraper for everything else). The ▾ menu forces another source, remembered per system, with a way back to the automatic choice. Replaces the three ScreenScraper / Arcade DB / Steam buttons
- **Scrape comparison**: each field shows the current value next to the proposed one, images side by side with their size in pixels, marked *New*, *Different* or *Replaces*. Only what the game is missing is ticked; *Fill gaps* / *Replace all* / *None* presets; identical fields and fields the source does not have are listed at the bottom; the apply button counts the selected fields and has the focus (Enter applies)
- Proposed images are downloaded once for the preview, kept for a day in `cache/remote/`, and reused when applied: no second ScreenScraper download (quota). Previews are addressed by a key, so ScreenScraper URLs, which carry the member login, never appear in an address or in the server log
- `preset` in the scrape apply routes (`"missing"` or `"all"` instead of a field list): the server selects the fields itself, ready for a future batch scrape
- **Game sheet**: media gallery where each media keeps its shape (masonry of columns, larger on big screens) with its size in pixels or video length; missing media grouped as small drop targets that also open a file picker on click; *Replace* button on each media
- **Single save bar** under the editor: lists the unsaved changes, *Save* (`Ctrl+S`) and *Discard changes*; changed fields are marked. Replaces the three separate Save buttons
- **Rating in stars** (half steps, keyboard arrows), **release date picker** (stored as `YYYYMMDDT000000`; a value it cannot show is kept and displayed), **language and region lists** named in the interface language (values outside the list such as `en,fr` are kept), **suggestions** for developer, publisher, family, players and arcade system from the values already in the gamelist
- `POST /api/game/<index>`: saves name, description and metadata together, validated first, in one write of `gamelist.xml`
- **Game list thumbnails**: screenshot (or box, mix, logo) of each game, generated once by the app and cached in `cache/thumbs/` (WebP, refreshed when the image changes)
- **Media count per game** (`4/10`, green when complete) with the list of missing media on hover, instead of the unlabeled dots
- **Single media filter** menu with the number of games missing each media, instead of twelve chips
- **New interface foundation** (dark theme): three areas (game list, media, description and metadata side panel), design tokens in `static/style.css` ready for a light theme, embedded SVG icons (Tabler) instead of emoji, embedded fonts (IBM Plex Sans with Cyrillic, Saira Condensed for titles) so the UI works offline
- Save buttons stay quiet and turn violet only when that part has unsaved changes; confirmation buttons name the action ("Delete", "Quit"…)
- Keyboard shortcuts shown in the status bar, translated
- Screenshot in the README; guard tests for icons, fonts and emoji
- **Unsaved changes are protected**: switching game, reloading, opening another gamelist, scraping or quitting with unsaved edits asks *Save / Don't save / Cancel*; closing the window asks too. Save buttons with pending changes are highlighted and the status bar lists the changed fields
- Browser tests (Playwright + Chromium, `python -m pytest -m e2e`), run by the CI
- `--no-browser` command-line option: start the server without opening a window
- CI builds the Windows `.exe`, starts it and checks the UI, assets and API; the `.exe` is attached to each run
- ScreenScraper system ids for all RetroBat folders (138 → 271 entries: CPS1/2/3, Cave, ST-V, Teknoparrot, MSX2+, FM Towns, ports…), built from RetroBat's `es_systems.cfg` and EmulationStation's ScreenScraper tables
- Tests (`tests/`, `pytest.ini`, pytest via `requirements-dev.txt`): ScreenScraper map, game identity, security, version, translations (13 languages, same keys and placeholders)
- GitHub Actions CI: tests on Windows and Linux, Python 3.9 and 3.13, plus `app.js` syntax check

### Changed
- Scrape apply: ScreenScraper, Arcade Database and Steam share one implementation (`gme/scrapers/apply.py`, `compare.py`); metadata go through the same validation as a manual edit (a rating from a source is normalized, an invalid one is reported)
- Downloaded media are written atomically, and a Steam trailer is downloaded to a temporary file first: an interrupted download no longer leaves a truncated file in place of the previous one
- **Much faster with large gamelists**: on a realistic 30,000-game MAME list the app now opens in 1 s instead of 14 s and opens a game in 0.17 s instead of 1.4 s. The game list is virtualized (about 40 rows in the page instead of 420,000 elements), the server builds it in one pass (2.0 s → 0.3 s) and sends 3 times less data: only filled fields, descriptions loaded when a game is opened
- "Delete this game" moved from the app bar to the game header; the window adapts below 1280 px (icon-only bar buttons) and 1100 px (metadata under the media)
- Text, field outlines and focus rings meet WCAG AA contrast
- `app.py` (3,850 lines) split into the `gme/` package: `editor`, `scrapers/ss|adb|steam|common`, `xml_store`, `media`, `systems`, `arcade`, `security`, `i18n`, `window`, `server`, `main`… Code moved verbatim (152 of 161 definitions identical by AST comparison, the 9 others are the intended edits), Flask blueprints per area, no behaviour change; `app.py` stays the entry point (`python app.py`, `Lancer.bat`, PyInstaller)
- README rewritten for the current version: removed the obsolete Setup installer (v1.1.3) and the duplicated "Option B", added Steam, Pillow, safety notes and a Development section
- Release notes moved from the repository root to `docs/release-notes/`

### Removed
- Language flags loaded from flagcdn.com (an outside website): languages and regions are now named lists, everything works offline
- Repository cleanup: `PUBLISH_v1.1.3.bat` (one-off publish script), `generate_icons.py` with `icon_data/` and `icons_*.json` (base64 copies of icons already in `static/`), unused root `icon.png`

### Fixed
- Scrape applied fields the user had not ticked: the ScreenScraper thumbnail, bezel and Pad2Key were always downloaded (replacing existing files), and Arcade Database always wrote the arcade system name. They are now rows of the comparison like the others
- A field ticked while the source had no value for it erased the game's value; a scrape now never erases anything
- An invalid rating rejected by the metadata route left the other submitted fields changed in memory, so the next save of anything wrote them too. Values are now all validated before anything is changed
- Media messages showed the internal field name (`boxart`) instead of its translated label
- **`gamelist.xml` could be seen empty, or lost, during a save**: the file was truncated then rewritten, so a program reading it at that moment (EmulationStation, another editor) got an empty file, and a crash or power cut mid-write destroyed it. Saves now write a temporary file next to it and swap it in atomically; `screenscraper_config.json` too. On Windows, if another program holds the file open, the save retries briefly then writes in place as before
- Metadata labels were hard-coded in English or French ("Releasedate", "Developer", "Genre principal"…): they now follow the interface language
- The backup checkbox of confirmation dialogs showed its French text twice
- **Saving metadata erased the genre** when it was not in the built-in French list (e.g. `Platform` from ScreenScraper EN or another scraper). Such a genre is now shown and kept as-is
- Saving now sends only the fields you changed: an untouched field (genre, `kidgame` = `1`, `lang` = `en,fr`…) is never rewritten
- Escape now closes the "Open gamelist" dialog
- Header showed **v1.2.0** instead of 1.3.0: the version is now rendered from `APP_VERSION` / `APP_RELEASE_DATE` in `app.py` (header + About), no hard-coded copy left in the UI
- Per-game actions (edit, upload, clear, scrape/apply, **delete**) could hit **another game** when `gamelist.xml` changed after the list was loaded (games are addressed by XML position). The UI now sends the game `<path>`; the server re-targets the request if the game moved, or answers 409 and the UI reloads the list. Selection is kept by path on reload
- ScreenScraper system map: 14 wrong ids pointed at other systems and degraded matching (hash and search fell back to "no system"): Naomi 142→56 (was Neo-Geo), Atomiswave 148→53 (Irem), Model 2 149→54 (Seta), Model 3 150→55 (Midway), VIC-20 118→73, PET 120→240, Plus/4 119→99, PC-88 121→221, PC-98 122→208, Pico-8 211→234, WASM-4 0→262, Naomi 2 →75, C128 →66 (as RetroBat); duplicate keys removed; `trsdos` removed (100 is Super A'Can)

### Security
- Reject cross-site requests (CSRF) and non-local `Host` headers (DNS rebinding): a web page open in the browser could previously trigger delete / purge / upload / shutdown on the local server

## [1.3.0] - 2026-09-01

### Added
- Media fields **support** (`cartridge`), **boxart**, **fanart**, **mix**, **maps** (drag-and-drop + ScreenScraper)
- Persistent ScreenScraper media-type prefs in **Outils** (image ss/sstitle, boxart box-2D/box-3D, mix v1/v2)
- RetroBat-aligned extras: auto **thumbnail**, **bezel**, **Pad2Key** (`.keys`), **family**, **region**, flags favorite / hidden / kidgame
- **Steam** trailer scraper (FR when available, 720p if ≤ 50 MB else 480p)
- **Arcade system** metadata (`arcadesystemname`) from MAME driver (CPS1, Neo-Geo, …) via Arcade DB page + optional `mame.xml`
- Lightbox preview when clicking an image
- Select all / Deselect all in SS, Arcade DB and Steam apply modals
- Application window (Chromium `--app=`) when Edge/Chrome/Brave is available

### Changed
- Arcade DB media map: **PCB → Support**, **Cabinet → Boxart**, **Flyer → Boxback**, **Decal → Marquee**
- Arcade DB uses `query_mame_media` to fetch PCB / Decal
- `arcadesystemname` left empty when the driver is named after the single game
- Kidgame is no longer inferred automatically from PEGI/ESRB
- Arcade DB cabinet is no longer written to fanart
- Version **1.3.0**

### Fixed
- ScreenScraper boxback solid-green placeholders are ignored (no file, no XML path)
- Image downloads use a real extension (magic bytes), not `.php`
- Strict ScreenScraper types: no unwanted fallbacks (e.g. support-texture)

## [1.2.0] - 2026-08-24

### Added
- **Windows standalone `.exe`** (PyInstaller) — double-click, no Python install required for end users
- **Start without a gamelist** — open any `gamelist.xml` from the **Gamelist…** menu (auto-prompt on first launch)
- Optional CLI / drag-and-drop of a gamelist onto the `.exe` still supported
- Browser opens automatically on startup
- Empty-state CTA when no gamelist is loaded

### Changed
- App no longer blocks on console path input
- PyInstaller-aware paths: templates/static from bundle; config (`screenscraper_config.json`) next to the `.exe`
- Version **1.2.0**

### Build (developers)
- `BUILD_EXE.bat` / `GamelistMediaEditor.spec` on Windows with Python + PyInstaller

## [1.1.3] - 2026-08-16

### Added
- **About** dialog (click the logo / title in the header) — same layout as RomSet Verifier
  - Author portrait, version, release date, license, repository, stack
  - Links to GitHub profile and repository
- Header **brand button** uses the app favicon as logo

### Changed
- Version constant **1.1.3** (UI About, console banner, User-Agent)

## [1.1.2] - 2026-08-16

### Added
- **Open another gamelist.xml** without restarting the app (header button **Gamelist…**)
- **In-app file browser**: folders, `.xml` files, parent navigation, Windows drive roots
- Browser opens by default on the **parent folder** of the current gamelist
- **Recent gamelists** list (stored in the browser)
- Paste full path still supported; double-click a `gamelist.xml` to open it immediately
- API: `GET /api/browse`, `POST /api/open-gamelist`, `GET /api/session`

### Changed
- `APP_DIR` separated from media `BASE_DIR` so switching systems is safe
- `/api/games` also returns `xml_path` / `base_dir`

## [1.1.1] - 2026-08-08

### Added
- **Internationalization (i18n)** for the full UI and server API messages
- **13 languages**: Français, English, Español, Deutsch, Italiano, Português, Nederlands, Polski, Türkçe, Svenska, Norsk, Dansk, Русский
- Language selector in **Tools** with explicit **Apply language** action (choice stored in the browser)
- Client sends `X-Locale` so error / quota messages from the server match the selected language
- Locale files under `static/locales/*.json` (easy to extend)

### Changed
- Unified app version constant **`APP_VERSION = 1.1.1`** (User-Agent, console banner, Arcade DB UA)
- Remaining hard-coded French status / toast / scrape strings moved into locale files

### Fixed
- Language change now applies reliably after using the Apply button
- Server messages (invalid index, missing fields, file not found, scrape errors) follow the UI language

## [1.1.0] - 2026-08-06

### Added
- **ScreenScraper** integration: per-field scrape, candidate picker, zip-inner ROM hashing, optional member boost (Tools)
- **Arcade Database** (Arcade Italia) scrape button for MAME/FBNeo-style romsets
- Loading spinner during scraper requests
- System name badge in the header bar
- Clearer API error handling (network, HTTP, login, **quota / rate limits**)
- Client-side throttling for ScreenScraper and Arcade Database requests

### Changed
- Tools panel: ScreenScraper member credentials only (developer credentials are built into the app)
- Unified scrape apply modal for both scrapers

### Fixed
- Wrong ScreenScraper developer password encoding (`O` vs `0`)
- `amiga500` and many other RetroBat folder names mapped to ScreenScraper system IDs
- Scrape button passing a pointer event as `gameid`

## [1.0.2] - 2026-08-06

### Added
- **Reload** button — re-read `gamelist.xml` from disk while keeping the current selection when possible
- Client-side **upload size limit** (50 MB), aligned with the server
- Process-level **XML write lock** to serialize saves and backups
- Auto-delete of the **previous media file** when replacing with a different path/extension (e.g. `.png` → `.jpg`)
- Genres loaded from **`static/genres.json`** (easier to maintain)
- Accessibility basics: `aria-*` on list, filters, dialogs; focus-visible styles

### Changed
- Safer path resolution for `/media/` (no path traversal; fixed `lstrip("./")` edge case)
- URL downloads: hard **50 MB** cap with streaming
- `Ctrl+S` stops the save chain on the first failure (name → desc → meta)
- Confirmation modals unified (clear field / quit / destructive actions)
- UI polish: no inline styles, CSS helpers, shutdown screen as a proper class
- XML parse **cache** (mtime-based) + `get_game_elem` helper

### Fixed
- Path sanitization that could turn `../x` into a relative path under the media root
- Filter / list logic consolidated (`getFilteredGames`)
- Debounced search to avoid re-rendering on every keystroke

## [1.0.1] - 2026-08-05

### Added
- **Missing media filters** with live counts (no image / video / marquee / manual / boxback, or any missing)
- **Keyboard navigation** in the game list (Up/Down, Page Up/Down, Home/End)
- Shortcuts: **Ctrl+S** (save), **Ctrl+F** or **/** (search)
- **Tools** panel for global actions
- Manual **gamelist.xml.bak** backup
- Optional backup checkbox before purge regions / delete game
- **Quit** button (stops Flask server; console closes when using Lancer.bat)
- **Windows Setup** installer (`Installer.bat` + `Install.ps1`): choose folder, install Python if needed, dependencies, shortcuts

### Changed
- Header cleaned up (region purge moved into Tools)
- Status bar shows keyboard hints
- Safer confirmation dialogs for destructive actions

### Fixed
- JavaScript `escapeHtml` syntax error that prevented the game list from loading
- Windows batch files line endings (CRLF) for reliable launchers
- PowerShell installer encoding issues on French Windows

## [1.0.0] - 2026-08-02

### Added
- Initial public release
- Drag-and-drop media editor for image, video, marquee, manual, boxback
- Metadata editing (name, desc, genre, rating, dates, publisher, lang flags, etc.)
- Purge all `<region>` tags
- Delete game (ROM + media + XML)
- Favicon / app icon, Lancer.bat, bilingual README
