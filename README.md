# OpenLP Helper (OpenLP-pomoshtnik)

Small Windows helper for **OpenLP 2.4.x**. OpenLP's old remote API can search and show existing songs, Bibles and
images, but it cannot *add* songs or pictures. This helper runs on the OpenLP computer, listens on the local network
(port 4318) and writes songs and images sent from the **Pesnarka Pro** Android app into OpenLP's own databases
(`songs.sqlite`, `images.sqlite`).

Помощна програма за **OpenLP 2.4.x** — приема песни и картинки от приложението *Песнарка Про* (Android) и ги записва в
базите на OpenLP, защото дистанционното API на OpenLP 2.4 не може да добавя песни и картинки.

## Safety / Безопасност
- Only **adds** records; never deletes or edits existing ones. Does not add a song if the title already exists.
- Makes a daily backup of the databases (folder `_pomoshtnik-kopie` next to the database).
- Accepts requests from private/local networks only. No internet access, no telemetry.

## Use / Използване
1. Run `OpenLP-pomoshtnik.exe` (or `python openlp_helper.py`) on the OpenLP computer; keep the window open.
2. Allow inbound TCP 4318 for your local network in Windows Firewall, e.g. (admin PowerShell):
   `New-NetFirewallRule -DisplayName "OpenLP helper 4318" -Direction Inbound -Protocol TCP -LocalPort 4318 -RemoteAddress 192.168.0.0/24 -Action Allow`
3. Different database location: `--db "PATH\songs.sqlite"`; different port: `--port 4318`.

## API
- `GET /ping`
- `POST /add_song` — JSON `{"title": "...", "lyrics": "verse1\n\nverse2"}`
- `POST /add_image?name=NAME` — body: JPEG or PNG bytes; returns `{"id": "<path>"}` usable with OpenLP `/api/images/live`.

## Download / Сваляне
Releases: https://github.com/prosveten-design/openlp-pomoshtnik/releases (built from this repository by GitHub Actions).

## Code signing policy
Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).
This project uses the SignPath Foundation for code signing: release `.exe` files are built from this repository by
GitHub Actions and signed by SignPath Foundation.

## Privacy policy
This program does not collect, store or send any personal data and makes no internet connections. It only listens on the
local network, accepts songs and images sent by the user's own Pesnarka Pro app, and writes them to the user's local OpenLP
databases on the same computer.

## License
MIT — see [LICENSE](LICENSE).
