# OneMap Meeting Point API

Live: <https://onemap.moafiqapi.com> — interactive docs at
<https://onemap.moafiqapi.com/docs>.

This project accepts postal codes or addresses and returns one middle GPS
coordinate.

## Run locally

```bash
cd /Users/davegns/Desktop/Python/onemap_meetup
python3 -m uvicorn api:app --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000/docs` for the interactive API page.

## OneMap authentication

The simplest option is your OneMap email and password. The app then requests a
fresh token whenever the old one expires.

```bash
export ONEMAP_EMAIL="you@example.com"
export ONEMAP_PASSWORD="your-password"
```

On this Mac, you can store them in the Keychain instead of a shell variable:

```bash
python3 store_credentials.py   # choose 2: Email + password
```

If you prefer a direct access token (~3 day lifetime), set:

```bash
export ONEMAP_TOKEN="your-full-access-token"
```

Tokens are long (~570+ characters), which is more than the macOS Keychain can
hold in one item, so the app keeps them in `~/.onemap_meetup/token` with
owner-only permissions (mode 600). Email and password stay in the Keychain.

For a Coolify deployment, add `ONEMAP_EMAIL` and `ONEMAP_PASSWORD` (or a single
`ONEMAP_TOKEN`) to the application's environment variables. Never commit them to
source code.

## API request

```bash
curl -X POST "http://127.0.0.1:8000/meeting-point" \
  -H "Content-Type: application/json" \
  -d '{
    "locations": ["238823", "Marina Bay Sands"],
    "strategy": "centroid"
  }'
```

Each request accepts between one and ten locations. The `centroid` strategy
averages the latitude and longitude values. This is the
default and gives the arithmetic middle. `median` minimises total travel
distance, while `minimax` minimises the longest distance to one location.

## Coolify deployment

Create a Dockerfile-based application in Coolify and use:

- Build: Dockerfile
- Port: `8000`
- Health check path: `/health`
- Environment: `ONEMAP_EMAIL=<your email>` and `ONEMAP_PASSWORD=<your password>`

Create applications through the Coolify web page. Applications created through
Coolify's REST API finish deploying in a few seconds without building an image
and never receive a route from the proxy, so they answer `404 page not found`.

