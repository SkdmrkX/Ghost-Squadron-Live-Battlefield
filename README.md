# Ghost Squadron Live Battlefield v0.1
Standalone read-only DCS simulator spectator prototype. No mission or bot modifications.
## Railway
Create a NEW service from a new GitHub repository containing these files. Railway builds the Dockerfile. Generate a public domain. Default MODE=demo shows explicitly simulated aircraft. Open the domain and test filters and follow mode.
## Live mode
Set MODE=live, TACVIEW_HOST to your authorized DCS telemetry hostname (no scheme), TACVIEW_PORT (default 42674), TACVIEW_PASSWORD if required, and VIEW_KEY to a long random shared spectator password. Redeploy. Enter VIEW_KEY in the browser. Never publish credentials in Discord. The host must expose authorized Tacview RTT; the game port is not necessarily the telemetry port. This does not bypass server restrictions. Use HTTPS. The TCP telemetry protocol itself is unencrypted. The connector tries CRC64 and legacy CRC32 password hashes on reconnect. Live data is limited to objects and properties exported by the server. No campaign zone ownership, kill feed, trails, 3D, Discord OAuth or embedded Activity yet. Map tiles are modern OSM, not historical DCS terrain. No actual video. No automatic Discord channel creation: create #live-tactical-map, restrict it to desired roles, pin the Railway URL and distribute the key privately. Shared key is not per-user authorization; rotate it when membership changes. Demo mode is public unless VIEW_KEY is set. Do not expose live enemy data to players if against server rules.
## Local
pip install -r requirements.txt
uvicorn app:app --port 8080
Open http://localhost:8080
## Rollback
Delete or stop only the new Railway service and remove the pinned link. Existing services remain unchanged.
## Protocol
https://raia-software-inc.gitbook.io/tacview/technical-documentation/real-time-telemetry-public-protocol
