# Facebook Content Monetization & Reels Publishing Rules (Verified 2026-12-20)

- **Reels Publishing API Guide:** https://developers.facebook.com/documentation/video-api/guides/reels-publishing
- **Meta App Modes:** https://developers.facebook.com/documentation/development/build-and-test/app-modes
- **Community Standards:** https://transparency.meta.com/policies/community-standards/
- **No Native IG→FB API Cross-Post Toggle:**
  - Publishing via Instagram Graph API (`/{ig-user-id}/media`) does **NOT** trigger the mobile app's auto-share-to-Facebook setting.
  - Facebook Page Reels must be uploaded separately to `/{page-id}/video_reels` (cap: **30 API-published Reels per rolling 24h**).
- **Monetization (India Eligible):**
  - Unified invite-only **Facebook Content Monetization** merges Ads on Reels, In-Stream Ads, and Performance Bonus.
  - *Limited Originality of Content* triggers a **90-day demonetization penalty**. Always upload watermark-free original 2K 9:16 renders.
- **ShortVideo Multi-Workspace Solution:**
  - Keep Primary Zernio API key for Instagram + YouTube; route Facebook through an optional encrypted secondary Zernio API key (`zernioPlatformApiKeys.facebook`).
