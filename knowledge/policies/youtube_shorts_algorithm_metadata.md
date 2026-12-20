# YouTube Shorts Algorithm, Packaging & Data API v3 Specs (Verified 2026-12-20)

- **Official Upload API Reference:** https://developers.google.com/youtube/data/reference/rest/v3/videos/insert
- **Official Quota Calculator:** https://developers.google.com/youtube/data/determine_quota_cost
  - `videos.insert` and `search.list` run in dedicated 100 calls/day buckets (1 unit/call). `captions.insert` costs 400 units from the 10,000-unit general pool.
- **Packaging Defaults for `@SochWhatIf`:**
  - `categoryId`: **`"24"` (Entertainment)** — matches top channel Shorts (vs `"28"` Science & Tech which mis-seeded traffic).
  - `defaultLanguage` / `defaultAudioLanguage`: `"hi"`.
  - Custom thumbnail limit: **<= 2 MB** (ShortVideo auto-converts PNGs > 1.9 MB to RGB JPEG).
  - Titles: Must always retain the **core subject noun** (e.g. `Rs 10 Litre Petrol Mile Toh Kya Hoga?`), never drop the noun after currency/number prefixes.
  - Shorts Feed signals: *Viewed vs Swiped Away*, *Engaged Views*, *Average Percentage Viewed*, and seamless loop replay.
