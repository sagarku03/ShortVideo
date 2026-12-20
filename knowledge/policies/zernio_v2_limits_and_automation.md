# Zernio API v2 Limits, Pricing & Multi-Workspace Routing (Verified 2026-12-20)

- **Docs:** https://docs.zernio.com/ | **Pricing:** https://zernio.com/pricing
- **Pricing / Limits:** First **2 connected accounts free per workspace**; 3–10 accounts billed at `$6/account/mo`.
- **Upstream Platform Caps:**
  - Instagram: **25 API-published posts / 24h rolling** (100 overall cap).
  - Facebook Page: **30 API-published Reels / 24h rolling**.
  - YouTube: Managed via Data API daily upload quota bucket (100 calls/day default).
- **Multi-Workspace Per-Platform Routing in ShortVideo:**
  - Vault file `~/.config/shortvideo/secrets.enc.json` (`0600`, AES-256-GCM + scrypt) holds primary `zernioApiKey` (e.g. IG + YT) plus optional `zernioPlatformApiKeys` (e.g. `{"facebook": "..."}`).
  - `publish_episode_via_zernio` automatically splits platform calls by API-key fingerprint and caches uploads per key scope so keys never collide.
  - Note: Always follow Zernio Terms of Service when creating workspaces/accounts.
- **Webhooks:** Standard Webhooks v2 (`webhook-id`, `webhook-timestamp`, `webhook-signature` HMAC-SHA256); respond `2xx` within 5 seconds.
