# Instaloader Public Scraper (Railway)

Self-hosted, free, username-only Instagram public profile scraper using Instaloader 4.16+.

## Endpoints
- `GET /health`
- `GET /posts?username=academiadeletras.ita&limit=6`
- `GET /image/{shortcode}` (redirect to fresh CDN URL)

## Note on Railway datacenter IPs
Instagram redirects datacenter IPs (including Railway's shared egress IPs) to `/accounts/login/`.
When running on a residential/ISP IP (e.g. self-hosted WordPress container on a local machine),
anonymous profile scraping works with username only — no Instagram login or password required.
