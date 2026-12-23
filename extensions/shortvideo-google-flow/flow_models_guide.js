// Google Flow Models Guide for Google Flow (Omni Flash 1.2, Veo 3.1 Lite & Nano Banana) - updated Nov 21 2026

export const FLOW_OPTIONS = {
  // Source: Google Flow help "Learn about Google Flow models" + "Manage your credits" (checked Nov 21 2026).
  videoModels: [
    {
      id: "omni-flash-1.2",
      name: "⚡ Omni Flash 1.2 (Default since Nov 5 2026)",
      status: "current",
      description: "Default Flow video model. Per-second billing: 3 credits/s at 720p, 1 credit/s at 360p. Clips 3-15s (10s on the free plan). Only model that can extend videos (Omni Extend, 3-10s per extension, Google AI Plus/Pro/Ultra, web only).",
      durations: [3, 5, 8, 10, 15],
      aspectRatios: ["16:9", "9:16"],
      canExtend: true
    },
    {
      id: "veo-lite",
      name: "Veo 3.1 Lite",
      status: "current",
      description: "Fast, low-cost Veo model: 10 credits per generation (5 on Ultra). No extend support (Veo Extend retired Nov 5 2026).",
      durations: [4, 6, 8],
      aspectRatios: ["16:9", "9:16"],
      canExtend: false
    },
    {
      id: "veo-quality",
      name: "Veo 3.1 Quality (retiring Dec 5 2026)",
      status: "retiring",
      retiresOn: "2026-12-05",
      description: "Retires Dec 5 2026. Use Omni Flash 1.2 for new work.",
      durations: [4, 6, 8],
      aspectRatios: ["16:9", "9:16"],
      canExtend: false
    },
    {
      id: "veo-fast",
      name: "Veo 3.1 Fast (retiring Dec 5 2026)",
      status: "retiring",
      retiresOn: "2026-12-05",
      description: "Retires Dec 5 2026. Use Veo 3.1 Lite or Omni Flash 1.2.",
      durations: [4, 6, 8],
      aspectRatios: ["16:9", "9:16"],
      canExtend: false
    },
    {
      id: "veo-omni",
      name: "Omni Flash 1.1 (retiring Dec 5 2026)",
      status: "retiring",
      retiresOn: "2026-12-05",
      description: "Previous Omni Flash. Retires Dec 5 2026; Flow Studio maps unversioned 'omni' requests to Omni Flash 1.2.",
      durations: [4, 6, 8, 10],
      aspectRatios: ["16:9", "9:16"],
      canExtend: false
    }
  ],

  imageModels: [
    {
      id: "🍌 Nano Banana 2.1",
      internalKey: "BELUGA",
      name: "🍌 Nano Banana 2.1 (Active Default)",
      status: "current",
      description: "Active default flagship image generator with reliable quota and crisp style adherence (all 14 aspect ratios, native 1k/2k + 2K/4K/8K upscale). Auto quota fallback: Nano Banana 2.1 -> Nano Banana 2 Lite.",
      outputsPerPrompt: [1, 2, 3, 4],
      resolutions: ["1k", "2k"],
      upscaleResolutions: ["2K", "4K", "8K"],
      aspectRatios: ["8:1", "4:1", "21:9", "16:9", "3:2", "4:3", "5:4", "1:8", "1:4", "9:16", "2:3", "3:4", "4:5", "1:1"]
    },
    {
      id: "🍌 Nano Banana 3",
      internalKey: "BELUGA_THINKING_MED",
      name: "🍌 Nano Banana 3",
      status: "current",
      description: "Heavy thinking-mode image generator (Low / Medium / High thinking level, native 1k/2k + 2K/4K/8K upscale, 14 aspect ratios, up to 14 reference images). Avoid for bulk Shorts unless explicitly requested due to tighter quota.",
      outputsPerPrompt: [1, 2, 3, 4],
      resolutions: ["1k", "2k"],
      thinkingLevels: ["Low", "Medium", "High"],
      upscaleResolutions: ["2K", "4K", "8K"],
      aspectRatios: ["8:1", "4:1", "21:9", "16:9", "3:2", "4:3", "5:4", "1:8", "1:4", "9:16", "2:3", "3:4", "4:5", "1:1"]
    },
    {
      id: "🍌 Nano Banana Pro",
      internalKey: "GEM_PIX_2",
      name: "🍌 Nano Banana Pro",
      description: "Professional creative studio model with high dynamic range and fine artistic styling.",
      outputsPerPrompt: [1, 2, 3, 4],
      resolutions: ["1k", "2k"],
      upscaleResolutions: ["2K", "4K"],
      aspectRatios: ["8:1", "4:1", "21:9", "16:9", "3:2", "4:3", "5:4", "1:8", "1:4", "9:16", "2:3", "3:4", "4:5", "1:1"]
    },
    {
      id: "🍌 Nano Banana 2 Lite",
      internalKey: "HARBOR_SEAL",
      name: "🍌 Nano Banana 2 Lite (Free / Quota Fallback)",
      status: "current",
      description: "Fastest low-cost model and automatic fallback when Nano Banana 2.1 quota limits are reached.",
      outputsPerPrompt: [1, 2, 3, 4],
      resolutions: ["1k", "2k"],
      aspectRatios: ["8:1", "4:1", "21:9", "16:9", "3:2", "4:3", "5:4", "1:8", "1:4", "9:16", "2:3", "3:4", "4:5", "1:1"]
    },
    {
      id: "imagen-3",
      internalKey: "NARWHAL",
      name: "Imagen 3 (legacy, not in Flow's Nov 2026 model list)",
      status: "legacy",
      description: "Legacy model alias; routed to Nano Banana 2.1 in Standard Mode.",
      outputsPerPrompt: [1, 2, 4],
      aspectRatios: ["16:9", "9:16", "1:1", "4:3", "3:4", "2:3", "3:2"]
    }
  ],

  generationModes: [
    {
      id: "agentMode",
      name: "Google Flow Agent Mode",
      description: "Direct integration with Google Flow's native Agent Mode: allows pasting complete multi-scene storyboards in one shot (<1s) for autonomous scene clustering, continuity, and asset links.",
      inputsRequired: ["storyboardText"]
    },
    {
      id: "textToVideo",
      name: "Text to Video",
      description: "Generates video directly from a descriptive natural language prompt.",
      inputsRequired: ["prompt"]
    },
    {
      id: "imageToVideo",
      name: "Image to Video (Start Frame)",
      description: "Animates a still start image into a coherent video sequence following the prompt instructions.",
      inputsRequired: ["prompt", "startImageId or startImage file"]
    },
    {
      id: "startAndEndVideo",
      name: "Start and End Frame Interpolation (Fl)",
      description: "Generates smooth temporal transitions between two specified keyframes.",
      inputsRequired: ["prompt", "startImageId", "endImageId"]
    },
    {
      id: "referenceImagesToVideo",
      name: "Reference Images to Video",
      description: "Preserves character likeness, clothing, color palette, or object identity using uploaded asset IDs.",
      inputsRequired: ["prompt", "referenceMediaIds"]
    },
    {
      id: "textToImage",
      name: "Text to Image",
      description: "Generates high-resolution images from prompt.",
      inputsRequired: ["prompt"]
    },
    {
      id: "imageToImage",
      name: "Image to Image",
      description: "Stylizes or expands upon reference images with prompt guidance.",
      inputsRequired: ["prompt", "referenceMediaIds"]
    }
  ],

  aspectRatios: {
    "8:1": "Wide Banner (ultra-wide header)",
    "4:1": "Panoramic banner",
    "21:9": "Cinematic widescreen",
    "16:9": "Widescreen / Landscape (YouTube, cinema, desktop displays)",
    "3:2": "Photo horizontal (35mm classic)",
    "4:3": "TV / Standard retro format",
    "5:4": "Print classic horizontal",
    "1:8": "Skyscraper ultra-tall vertical",
    "1:4": "Tall Banner vertical",
    "9:16": "Stories / Portrait (Shorts, Reels, TikTok, mobile feeds)",
    "2:3": "Poster vertical photography",
    "3:4": "Portrait classic vertical (@SochWhatIf comic panels)",
    "4:5": "Social vertical feed",
    "1:1": "Profile / Square (Instagram, square feeds, avatars)"
  },

  qualityResolutions: {
    "1k": "Image native 1K (default, fastest)",
    "2k": "Image native 2K / QHD export and upscale",
    "4k": "Ultra HD / 4K image & video upscale",
    "8k": "Master 8K image upscale (Nano Banana 3)",
    "360p": "Video draft 360p (Omni 1.2 Flash 1 credit/s)",
    "720p": "Video standard HD 720p (Omni 1.2 Flash 3 credits/s, Veo 3.1 - Lite)",
    "1080p": "Video Full HD 1080p export and upscale"
  },

  thinkingLevels: ["Low", "Medium", "High"],

  characterStudioEntryPoints: [
    "Top-right header 'Add media menu' (+) -> 'Create character'",
    "Top media filter bar 'Characters' -> 'New character'",
    "Direct SPA route '/project/<id>/character' (via flow_open_character_studio)"
  ],

  promptEngineeringTips: [
    "Specify Camera Motion: 'smooth slow pan left', 'tracking drone shot', 'low-angle push in', 'handheld documentary style'.",
    "Specify Lighting & Atmosphere: 'golden hour rim lighting', 'volumetric fog with cyan neon highlights', 'soft studio illumination'.",
    "Specify Dynamic Action: Clearly describe how subjects and surroundings evolve through time (e.g., 'water splashes outwards as the character leaps').",
    "Use Character Tags: Prefix character names with @ (e.g. '@hero running through the rain') when referencing saved project characters.",
    "Orderly Naming Convention: Include #tags in prompts (e.g. 'Cinematic hero #scene_01') to automatically name downloaded media files.",
    "Concatenation (isConcat): For continuous long-form storytelling, use isConcat=true to automatically feed the ending frame of each clip as the start frame of the next."
  ]
};

export function getFlowModelsGuideMarkdown() {
  return `# Google Flow Models Guide: Google Flow (Omni Flash 1.2, Veo 3.1 Lite & Nano Banana)

## Available Video Models (Nov 2026)
- **omni-flash-1.2** (Omni Flash 1.2, default since Nov 5 2026): Multimodal video + audio, 3–15s (10s on free plan). Only model supporting video extension (**Omni Extend**, 3–10s per extension, Google AI Plus/Pro/Ultra, web only).
- **veo-lite** (Veo 3.1 Lite): Ultra-fast, low-cost generation (10 credits, 5 on Ultra), 4/6/8s. Does NOT support Extend.
- **veo-quality / veo-fast / omni-flash-1.1**: Retiring Dec 5 2026 — prefer Omni Flash 1.2 or Veo 3.1 Lite for new work.

## Image Generation, Thinking Level & Quota Fallback Chain (Dec 2026 UI)
- **Nano Banana 2.1** (\`BELUGA\`, *Active Default*): Flagship fast model for @SochWhatIf 2D comic panels, supports all 14 aspect ratios and automatic fallback to \`Nano Banana 2 Lite\`.
- **Nano Banana 2 Lite** (\`HARBOR_SEAL\`): Free/fast automatic fallback when \`Nano Banana 2.1\` hits daily quota limits.
- **Nano Banana 3** (\`BELUGA_THINKING_MED\`): Explicit thinking-mode option (**Low** / **Medium** / **High** thinking level, native \`1k\`/\`2k\` + \`2K\`/\`4K\`/\`8K\` upscale, up to 14 reference images).
- **Nano Banana Pro** (\`GEM_PIX_2\`): High-detail studio option.

## Dec 2026 UI & Mobile WebView Fixes (v1.3.1)
- **Phone Standard Mode Submit Fix**: Verifies trusted native Android taps actually hit \`Start generation\` (\`flow-generate-icon-button button\`), falls back immediately to DOM dispatch if WebView zoom/DPI offsets a touch, dynamically captures rotated \`batchexecute\` RPCs & generating tiles, and auto-recovers into Agent Mode if Standard Mode still cannot dispatch.
- **Character Studio (3 Official Entry Paths)**: \`Add media menu\` (\`+\`) -> \`Create character\`, \`Characters\` filter -> \`New character\`, or \`/project/<id>/character\` (via \`flow_open_character_studio\`). Supports \`Nano Banana 2.1\` / \`Nano Banana 3\` / \`2 Lite\`, \`Format prompt\`, and \`@character\` discovery across \`Characters\` + \`Avatars\` tabs.
- **Add Ingredients Popover (\`+\`)**: Live tabs are \`All\`, \`Style\`, \`Images\`, \`Videos\`, \`Voices\`, \`Characters\`, \`Avatars\`, \`Uploads\`.
- **Agent Mode (Dec 2026 UI)**: \`flow-agent-mode-switch\` (\`Flow Agent\`, \`spark\`/\`spark_off\`), side panel via \`Use side panel\` (\`right_panel_open\`), sessions via \`Open session history\` (\`forum\`) -> \`Create new session\`, instructions via **Agent settings -> Memory -> Add new** (\`Memory title\` / \`Memory description\` / \`Use memory\`).

## Video & Image Modes
1. **textToVideo**: Text prompt -> video.
2. **imageToVideo**: Start frame -> video animation.
3. **startAndEndVideo**: Interpolates between start and end frames.
4. **referenceImagesToVideo**: Enforces character or style consistency from reference assets.
5. **textToImage**: Text prompt -> images.
6. **imageToImage**: Reference image blending -> images.

## Character Generation & Studio (@mentions)
Flow Studio directly automates Google Flow's native Character Studio (\`/project/<id>/character\`):
- **flow_generate_character_reference**: Takes \`character_name\` and \`prompt\` to generate character candidate cards in Flow's Character Studio using \`🍌 Nano Banana 2.1\` or \`Imagen 3\`, assign the official character handle (e.g. \`rohan_student\`), and save the character into the project library.
- **flow_upload_character_reference**: Uploads a local image file and registers it as a named character (supports \`auto_attach\`).
- **Reference in Prompts**: Once saved, reference characters using \`@character_name\` in subsequent image and video prompts (e.g. \`"@rohan_student studying at night with desk lamp"\`). Flow Studio automatically binds the character asset during generation.
- **Safe Mode Routing**: When generating character images or portraits, always use \`mode: "textToImage"\` and image models (\`🍌 Nano Banana 2.1\` or \`Nano Banana 2 Lite\`). Flow Studio guards against accidental video generation.

## Storytelling Concatenation (isConcat)
When \`isConcat: true\` is used during \`flow_batch_generate_standard\`, Flow Studio captures the ending frame of video \`N\` and supplies it as the \`start_frame\` (or Ingredients frame + preserved user references) for video \`N+1\`, ensuring seamless continuity across scenes.

## Google Flow Agent Mode Policy, Credit Economics & Autopilot Architecture
Google Flow Agent Mode allows users to submit complete multi-scene concepts and storyboards in a single shot. Flow Studio gives you 100% autonomous autopilot control over the Agent:

### 1. Credit Economics & Model Costs (Google help pages, Nov 2026)
- **⚡ Omni Flash 1.2 (default since Nov 5 2026)**: Per-second billing, **3 credits/s at 720p**, **1 credit/s at 360p**. Clips 3–15s (10s on free plan). Omni Extend: 3–10s per extension at the same per-second rate, paid plans only.
- **Veo 3.1 Lite**: **10 credits** per generation (**5** on Ultra). No extend.
- **Veo 3.1 Fast, Veo 3.1 Quality, Omni Flash 1.1**: Retire **Dec 5 2026**. Do not pick them for new work.
- **Veo Extend**: Retired **Nov 5 2026**. Extending requires Omni Flash 1.2 + Google AI Plus/Pro/Ultra. For older Veo clips, use \`flow_extract_video_frame\` + \`flow_generate_videos_standard\` with \`start_frame\`.
- **🍌 Nano Banana 2 Lite**: Default free image model. **🍌 Nano Banana 2.1**: Standard model. **🍌 Nano Banana Pro**: Default for Ultra.
- Image cost scales with outputs (\`x1\` is cheapest/fastest). Daily free allowance: 50 credits/day. Plus 200/month, Pro 1,000, Ultra 10,000 / 25,000.

### 2. Autopilot Mode & Zero-Approval Policy
By default, Google Flow Agent pauses and presents confirmation cards:
> *"Would you like me to kick off this 1 video generation, costing X credits? [Approve] [Always approve in project] [Reject]"*

Flow Studio eliminates these pauses with a 2-tier defense:
1. **Settings Auto-Configuration**: Flow Studio opens Agent **Settings** (bottom of the prompt box, Options icon) and sets **"Confirm before generating: Never"**. This natively authorizes Google Flow Agent to spend credits and render media automatically.
2. **Background Autopilot Watcher**: An event-driven polling watcher scans the canvas for any stray approval cards or dialogs and immediately triggers **"Always approve in project"** or **"Approve"** via trusted Pointer/Mouse events, guaranteeing zero conversational blocking.

### 3. Media Type & Model Selection in Agent Mode
Agent Mode is not limited to a single model. Flow Studio allows programmatic control over:
- **Video generation** section: default orientation (landscape/portrait), number of outputs, video model (Omni Flash 1.2 or Veo 3.1 Lite).
- **Image generation** section: default aspect ratio, number of outputs, image model (🍌 Nano Banana 2.1, 🍌 Nano Banana Pro, 🍌 Nano Banana 2 Lite).
- Configure via \`flow_configure_agent_mode_settings\`.

### Agent UI locations (Google help "Use the Google Flow Agent", Nov 2026)
| Feature | Where to click |
|---|---|
| Agent on/off | Project prompt box -> **Agent** (select again to turn off) |
| Full chat | Agent prompt box -> **Expand** -> expanded Agent side panel |
| Sessions | Side panel top -> **Menu** -> **Create a new session** / select / More > Rename, Delete |
| Agent Instructions | Bottom of prompt box -> **Agent Instructions** -> **Add instruction** -> **Done** |
| Settings | Bottom of prompt box -> **Settings** (Options icon) |
| References | Bottom of prompt box -> **Add**, or drag assets into the prompt box |
| Extend video | Omni Flash 1.2 only (**Omni Extend**), paid plans, web |

### 4. Persistent Custom Instructions (\`article_spark\`)
Flow Agent supports persistent project guidelines:
- Flow Studio opens the Agent instructions modal (\`article_spark\` button -> \`.instructions-container\`).
- Injects custom directives (e.g. *"2D Documentary Realism, Chiaroscuro Lighting, Zero AI Morphing, Die-Cut Contours"*).
- Directorial rules persist across all autonomous scene generations within the session.
- Manage via UI or via \`flow_set_agent_custom_instructions\`.

### 5. Character Consistency in Agent Mode
- **@character Tagging**: Characters saved in Flow's Character Studio are automatically referenced using \`@handle\` (e.g. \`@sam_detective\`, \`@maya\`). Flow Agent binds the corresponding reference card across scenes.
- **Terminal Frame Chaining**: For continuous video sequences, Flow Studio can extract in-memory HTML5 Canvas video terminal frames to anchor sequential visual continuity.

### 6. Selecting & Disconnecting Flow Agent (Nov 2026 UI + v1.2.5 Mode Switch)
- **Spark switch**: Google Flow Agent is now a **spark switch inside the prompt box, next to the generate button**. Flip it on at any time to brainstorm ideas, generate batches of images or videos, or organize the project. Flow Studio finds it automatically (older canvases with the \`button.agent-mode-chip\` pill still work).
- **Quick answers above the prompt box**: Agent replies and updates appear right above the prompt box. "Read more" or "Use side panel" opens the full chat; Flow Studio opens the side panel automatically when an approval or question is waiting (\`flow_open_agent_chat_panel\` does it on demand).
- **Faster model**: Flow upgraded the Agent model for faster responses and better reliability on multi-step creative tasks; the Tool Builder (custom Flow Tools) improved coding quality and precise edits.
- **Bidirectional Agent ↔ Standard Switching (v1.2.5)**: Switching back to Standard Mode closes any expanded Agent side panel (\`flow-agent-side-panel\` / \`.agent-panel-animation-container\`), deactivates the spark switch/Agent pill, invalidates stale settings caches, and waits cleanly for the Standard prompt box and \`Settings trigger\` before configuring or generating. \`flow_get_agent_mode_status\` reports \`standard_trigger\`, \`sub_editor\`, and \`in_project\`.
- **Disconnect / Exit Agent Mode**: toggle via \`flow_set_agent_mode_enabled {active:false}\` (or automatic \`ensureStandardMode\` on any Standard generation) to restore the standard prompt box, settings trigger, and manual model selectors cleanly without page reloads.

### 6b. Project Asset Search (Nov 2026)
- Search inside a project by name, prompt text, **or by describing what the asset looks like or is about**.
- **Exact matches show first** (name / prompt / metadata). **Similar results show second**: Flow matches on the image or video content itself (color, subject, mood). First pass from Google; quality of similar results is still improving.
- Tool: \`flow_search_project_assets\` {query} → \`exact[]\` + \`similar[]\`.
- Toggle programmatically via \`flow_set_agent_mode_enabled\`.

### 7. Google Flow Agent 24-Item Hard Ceiling & Smart Auto-Chunking Architecture
- **The Platform Limitation**: Google Flow Agent enforces a strict server-side ceiling:
  > *"I can only generate up to 24 items per request. Please specify a smaller count (up to 24) or let me know which specific numbers you'd like to create first."*
  Any prompt requesting e.g. "1 to 1000 images", "100 images", or a storyboard with >24 scenes is rejected by Flow Agent if sent as a single prompt.
- **Flow Studio 24-Item Auto-Chunking Solution**:
  1. **Pattern Detection**: Flow Studio automatically detects numeric ranges (e.g. \`1 to 1000\`, \`100 images from 1 to 100\`), bulk counts (e.g. \`generate 500 cars\`), or multi-scene storyboards (>24 scenes).
  2. **Mathematical Sharding**: The total count $N$ is partitioned into $\lceil N / 24 \rceil$ sequential batches of at most 24 items each:
     - Example (1000 items): 41 batches of 24 items + 1 batch of 16 items = 42 batches.
     - Example (100 items): 4 batches of 24 items + 1 batch of 4 items = 5 batches.
  3. **Sequential Back-to-Back Autopilot Queue**:
     - Flow Studio feeds Batch 1 (items 1–24) to Google Flow Agent.
     - The Autopilot Watcher automatically authorizes the credit confirmation card.
     - Flow Studio monitors Flow Agent's state (detects when the \`stop\` button clears and Flow Agent is idle).
     - Flow Studio automatically dispatches Batch 2 (items 25–48), then Batch 3, etc.
     - Continues seamlessly on 100% Autopilot until all 1000 items are generated!
  4. **Tools & Access**: Available via UI Side Panel, or programmatically via \`flow_run_agent_mode_bulk_queue\`.

### 8. Interactive Question Auto-Resolver & The 5 Pillars of Scene Consistency
- **Autonomous Question Handling**: During bulk generation or concept exploration, Google Flow Agent occasionally asks clarifying multiple-choice questions (e.g. *"What subject or topic would you like the 24 images to feature? (o) Numbers 1 to 24 ( ) Stickman Adventures ( ) Abstract Art Styles"* rendered in \`div.choice-container .option-row[role='radio']\`).
  - Flow Studio automatically evaluates the pending question cards.
  - Matches the options against active context keywords (e.g. topic/range).
  - Automatically clicks the matching option row via trusted MDC pointer and mouse events, or defaults to Option 0 (Flow Agent's primary intended choice).
  - Guarantees 100% Autopilot progress with zero pauses or manual clicking!
- **The 5 Pillars of Multi-Scene Consistency**:
  1. **World & Environment Anchoring**: Every generated scene locks the primary environment (e.g. tactile paper canvas \`#F8F6EF\`, consistent architectural motifs, horizon line).
  2. **Atmospheric Lighting Physics**: Unified key light direction, high-contrast chiaroscuro shadows, and identical color temperature across all sequential shots.
  3. **Protagonist & Entity Stability**: Hero characters and entities are anchored with persistent \`@handle\` tags (e.g. \`@sam_detective\`, \`@boy\`) ensuring fixed facial proportions, signature clothing, and zero AI morphing distortion.
  4. **Die-Cut Contour & Contact Shadow Law**: Visual assets receive continuous white outer die-cut borders (4-8px) and soft 2-tier ambient drop shadows, preventing flat or ungrounded sticker looks.
  5. **In-Memory Terminal Frame Chaining**: For continuous motion, previous clip terminal frames are grabbed in-memory and stacked into the prompt bar to guarantee absolute frame-to-frame continuity.

### 9. Universal Pre-Loaded Master Directives (Zero-Interruption & Anti-Drift Law)
- **Pre-Loaded for Everyone**: Google Flow Agent Mode automatically pre-loads and enforces the Master Autopilot & Consistency Directive on session start without requiring manual configuration.
- **Autopilot Mandate**: Google Flow Agent operates in 100% Autopilot Mode: no clarifying questions, no multiple-choice radio option stops, and no credit approval pauses.
- **Anti-Drift Collection Formula**: Bulk batches (e.g. numbers 1 to 1000, multi-scene storyboards) are locked into a single cohesive artistic collection with identical tactile canvas (\`#F8F6EF\`), matching architectural typography, uniform lighting angles, and zero style drift.

## Master Creative Director & Script Breakdown Protocol
When a user pastes ANY raw input (rough prompt, full story, bullet points, Hindi / multilingual script, or commercial brief):
- **flow_break_script_into_storyboard**: Automatically decomposes raw text into an advanced cinematic multi-scene storyboard (#scene_01, #scene_02).
- **Universal Entity Isolation**: Detects vehicles (@tesla_roadster), animals (@golden_tiger), characters (@samurai_kaito, @rohan), and hero products (@auraring).
- **Master Reference Ingestion**: Generates master reference prompts for Imagen 3 / 🍌 Nano Banana 2.1 or uploads local assets from \`assets/\`.
- **Autonomous Production**: Feeds the resulting script to \`flow_run_storyboard_pipeline\` for instant back-to-back video rendering, terminal frame grabbing, reference binding, and auto-download.
`;
}
