import { RPC, HELPER_VERSION } from './flow_rpc_constants.js';
export const IMAGE_MODELS = ['Nano Banana 2.1', 'Nano Banana 2 Lite', 'Nano Banana Pro', 'Nano Banana 3'];
export const LIVE_IMAGE_MODELS = ['Nano Banana 2.1', 'Nano Banana 2 Lite', 'Nano Banana 3'];
export const IMAGE_QUOTA_CHAIN = ['Nano Banana 2.1', 'Nano Banana 2 Lite'];
export const ALL_IMAGE_ASPECTS = ['8:1', '4:1', '21:9', '16:9', '3:2', '4:3', '5:4', '1:8', '1:4', '9:16', '2:3', '3:4', '4:5', '1:1'];
export const VIDEO_MODELS = ['Omni Flash 1.2', 'Omni 1.1 Flash', 'Veo 3.1 - Lite', 'Veo 3.1 - Fast', 'Veo 3.1 - Quality'];
export const LIVE_VIDEO_MODELS = ['Omni Flash 1.2', 'Veo 3.1 - Lite'];
const IMAGE_KEYS = { 'Nano Banana 3': 'BELUGA_THINKING_MED', 'Nano Banana 2.1': 'BELUGA', 'Nano Banana Pro': 'GEM_PIX_2', 'Nano Banana 2 Lite': 'HARBOR_SEAL' };
const IMAGE_QUOTA_ERR_RE = /quota|rate\s*limit|resource[_\s-]*exhausted|limit\s*(?:reached|exceeded|hit)|daily\s*limit|too\s*many\s*requests|\b429\b|insufficient.*credits|credits.*exceeded|out\s*of\s*credits|generation\s*limit|model\s*limit|try\s*again\s*later|temporarily\s*unavailable.*model|exceeded.*allowance|returned error \[?8\b/i;
export const isQuotaLimitError = text => IMAGE_QUOTA_ERR_RE.test(String(text || ''));
export function nextFallbackImageModel(currentModel) {
  if (currentModel === 'Nano Banana 3') return 'Nano Banana 2.1';
  const idx = IMAGE_QUOTA_CHAIN.indexOf(currentModel);
  if (idx >= 0 && idx + 1 < IMAGE_QUOTA_CHAIN.length) return IMAGE_QUOTA_CHAIN[idx + 1];
  return null;
}
const IMAGE_ASPECTS = { '1:1':1, '9:16':2, '16:9':3, '3:4':4, '4:3':5 };
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
export const DOWNLOAD_CONCURRENCY = 8;
const quoted = JSON.stringify;
export class FlowClient {
  constructor(chrome) { this.chrome = chrome; this.uploads = new Map(); this.attached = new Set(); this.pending = 0; this.history = []; this.serial = Promise.resolve(); this.active = new Map(); this.readyTab = null; this.libraryCache = new Map(); this.debugHeld = new Set();
    // The Chrome debugger is shared by every plugin and extension on a tab, so it is only held for a single upload and then released.
    try { chrome.debugger?.onDetach?.addListener(source => { if (source?.tabId) this.debugHeld.delete(source.tabId); }); } catch (_) {}
    try { chrome.tabs?.onRemoved?.addListener(tabId => { this.debugHeld.delete(tabId); if (this.readyTab?.id === tabId) this.readyTab = null; }); } catch (_) {}
  }
  exclusive(fn) { const next = this.serial.then(fn, fn); this.serial = next.catch(() => {}); return next; }
  async wait(probe, timeout = 10000, interval = 50, signal) { const end = Date.now() + timeout; do { signal?.throwIfAborted(); const value = await probe(); if (value) return value; await sleep(interval); } while (Date.now() < end); throw new Error('Flow timed out waiting for the page'); }
  async evaluate(tabId, fn, args = []) { try { const results=await this.chrome.scripting.executeScript({target:{tabId},world:'MAIN',func:fn,args});return results[0]?.result; } catch(error){this.readyTab=null;throw error;} }
  async js(tabId, expression) {
    const fn = new Function(`const s=window.__agFlow;if(!s||s.v!==${HELPER_VERSION})return {__missing:true};return (${expression})`);
    const result = await this.evaluate(tabId, fn);
    if (!result?.__missing) return result;
    await this.chrome.scripting.executeScript({ target:{ tabId }, world:'MAIN', files:['flow_composer_dom_helper.js'] });
    return this.evaluate(tabId, fn);
  }
  async tab() {
    if(this.readyTab && Date.now()-this.readyTab.at<30000)return this.readyTab.id;
    const flowTabs = (await this.chrome.tabs.query({})).filter(t => this.isFlowUrl(t.url));
    // Release any debugger this plugin still holds from an older version, so other plugins are never blocked by it.
    if (!this.releasedStale) { this.releasedStale = true; for (const t of flowTabs) if (!this.debugHeld.has(t.id)) await this.chrome.debugger?.detach?.({ tabId:t.id })?.catch?.(() => {}); }
    // Prefer a Flow tab that no other plugin/extension currently holds with the debugger.
    let tab = flowTabs[0];
    if (flowTabs.length > 1) { const busy = await this.foreignDebuggerTabs(); tab = flowTabs.find(t => !busy.has(t.id)) || tab; }
    if (!tab) tab = await this.chrome.tabs.create({ url:'https://flow.google.com/', active:true });
    else if (/\/404(?:$|[?#])/.test(tab.url || '')) await this.chrome.tabs.update(tab.id, { url:'https://flow.google.com/' });
    await this.wait(async () => { try { return (await this.js(tab.id, 's.ui()')).ready; } catch { return false; } }, 30000);
    // No permanent debugger attach here: holding it blocked every other plugin ("Another extension is attached to this tab").
    // If sitting on landing page without active project, auto-open/create so prompt box is immediately available
    try {
      const ui = await this.js(tab.id, 's.ui()');
      if (ui.ready && !ui.projectId) {
        const p = await this.createProject(tab.id, 'ShortVideo Flow Project');
        if (p?.projectId) await this.page(tab.id, p.projectId);
      }
    } catch (_) {}
    this.readyTab={id:tab.id,at:Date.now()};return tab.id;
  }
  isFlowUrl(url) { try { const u = new URL(url); return u.hostname === 'flow.google.com' || (u.hostname.includes('labs.google') && u.pathname.includes('/flow')); } catch { return false; } }
  async foreignDebuggerTabs() {
    try { const targets = await this.chrome.debugger?.getTargets?.(); return new Set((targets || []).filter(t => t.attached && t.tabId != null && !this.debugHeld.has(t.tabId)).map(t => t.tabId)); } catch { return new Set(); }
  }
  // Attach for a short job only. Returns true when this plugin owns the tab debugger, false if it stayed busy until `timeout`.
  async attachDebugger(tabId, timeout = 30000) {
    if (!this.chrome.debugger?.attach) return false;
    if (this.debugHeld.has(tabId)) return true;
    const end = Date.now() + timeout; let selfReset = false;
    for (;;) {
      try { await this.chrome.debugger.attach({ tabId }, '1.3'); this.debugHeld.add(tabId); return true; }
      catch (error) {
        const message = String(error?.message || error || '');
        if (/no tab|no target|cannot access|not found/i.test(message)) return false;
        // A stale attach left by an older copy of this plugin: drop it and try again.
        if (!selfReset && /already attached/i.test(message) && !/another/i.test(message)) { selfReset = true; await this.chrome.debugger.detach({ tabId }).catch(() => {}); continue; }
        if (Date.now() >= end) return false;
        await sleep(400); // another plugin is mid-upload; updated plugins release within seconds
      }
    }
  }
  async detachDebugger(tabId) { if (!this.debugHeld.delete(tabId)) return; await this.chrome.debugger.detach({ tabId }).catch(() => {}); }
  async helperTab(projectId) {
    const current = await this.chrome.tabs.get(this.readyTab?.id).catch(() => null);
    const base = current?.url && current.url.includes('labs.google/fx/tools/flow') ? 'https://labs.google/fx/tools/flow' : 'https://flow.google.com';
    const tab = await this.chrome.tabs.create({ url: base + (projectId ? `/project/${projectId}` : '/'), active: true });
    try { await this.wait(async () => { try { const ui = await this.js(tab.id, 's.ui()'); return ui.ready && (!projectId || ui.projectId === projectId); } catch { return false; } }, 45000, 200); }
    catch (error) { await this.chrome.tabs.remove(tab.id).catch(() => {}); throw error; }
    return tab.id;
  }
  async rpc(tabId, id, args, post = null, timeout = 30000) {
    const key = crypto.randomUUID();
    const start = await this.js(tabId, `s.rpcStart(${quoted(key)}, ${quoted(id)}, ${quoted(JSON.stringify(args))}, ${quoted(post)})`);
    if (!start?.ok) throw new Error(`Flow helper failed to start RPC ${id}`);
    const wrapped = await this.wait(async () => {
      const res = await this.js(tabId, `s.result(${quoted(key)})`);
      if (!res?.done) return false;
      if (res.error) throw new Error(res.error);
      return { value: res.value !== undefined ? res.value : null };
    }, timeout, 25);
    return wrapped.value;
  }
  async page(tabId, projectId, suffix = '') {
    if (!projectId) throw new Error('Google Flow projectId is missing');
    const target = `/project/${projectId}${suffix}`;
    if ((await this.js(tabId, 's.ui()')).path !== target) {
      if (this.pending) await this.wait(() => this.pending === 0, 240000, 100);
      const tab = await this.chrome.tabs.get(tabId).catch(() => null);
      const base = tab?.url && tab.url.includes('labs.google/fx/tools/flow') ? 'https://labs.google/fx/tools/flow' : 'https://flow.google.com';
      await this.chrome.tabs.update(tabId, { url: base + target });
      await this.wait(async () => {
        try {
          const ui = await this.js(tabId, 's.ui()');
          if (ui.path !== target || !ui.ready) return false;
          return Boolean(ui.prompt || ui.agentOn || (suffix === '/character' && await this.evaluate(tabId, () => !!document.querySelector('flow-character-prompt-box,textarea,[contenteditable=true]'))) || await this.evaluate(tabId, () => !!document.querySelector('div.ProseMirror, textarea, [contenteditable="true"], [aria-label*="prompt" i]')));
        } catch { return false; }
      }, 30000);
    }
  }
  async project(tabId,id,fresh=false) {
    let projectId=id;
    if(!projectId&&!fresh)projectId=(await this.js(tabId,'s.ui()')).projectId;
    if(!projectId||fresh)projectId=(await this.createProject(tabId)).projectId;
    await this.page(tabId,projectId);this.currentProjectId=projectId;return projectId;
  }

  async createProject(tabId, title) {
    const created = await this.rpc(tabId, RPC.CREATE_PROJECT, ['projects/*', [null, [title || new Date().toLocaleString('en-US', { month:'short', day:'numeric', hour:'2-digit', minute:'2-digit', hour12:false })]], [null, 22]], 'created');
    if (!created?.projectId) throw new Error('Google Flow did not return a projectId');
    return created;
  }
  async contents(tabId, projectId, cached = false) { const c=this.libraryCache.get(projectId);if(cached&&c&&Date.now()-c.at<5000)return c.value;const value=await this.rpc(tabId,RPC.PROJECT_CONTENTS,[`projects/${projectId}`],'contents')||[];this.libraryCache.set(projectId,{at:Date.now(),value});return value; }
  async media(tabId, id) { return this.rpc(tabId, RPC.GET_MEDIA, [id], 'media'); }
  async statusVideos(tabId, ids) { return this.rpc(tabId, RPC.VIDEO_STATUS, [null,null,ids.map(id => [id])], 'videoStatus'); }
  async begin(tabId) {
    const count = this.active.get(tabId) || 0; this.active.set(tabId, count + 1);
    if (!count) try { await this.chrome.antigem.automation({ tabId, busy:true }); await this.js(tabId, 's.freezeZoom(true)'); } catch(error) { this.active.delete(tabId); throw error; }
    if(!this.heartbeat)this.heartbeat=setInterval(()=>{for(const tabId of this.active.keys())this.chrome.antigem.automation({tabId,busy:true}).catch(console.error);},15000);
  }
  async end(tabId) { const count = Math.max(0, (this.active.get(tabId) || 0) - 1); if (count) { this.active.set(tabId,count); return; } this.active.delete(tabId); if(!this.active.size){clearInterval(this.heartbeat);this.heartbeat=null;} await this.js(tabId, '(s.blurAll(),s.freezeZoom(false))').catch(() => {}); await this.chrome.antigem.automation({ tabId,busy:false }).catch(() => {}); }
  async tapOrClick(tabId, target, domFallbackJs = null, capAfterSeq = null, opts = {}) {
    const expectSubmit = !!(opts.expectSubmit || capAfterSeq != null);
    let lastErr = null, shotDims = null;
    const armTap = () => this.js(tabId, 's.tapArm()').catch(() => null);
    const checkTap = async (arm) => {
      if (arm == null && capAfterSeq == null) return { hit: true };
      const seq = arm?.seq ?? 0;
      const submitSeq = arm?.submitSeq ?? 0;
      for (const waitMs of [40, 80, 140, 220]) {
        await sleep(waitMs);
        const r = await this.js(tabId, `({tap:s.tapSeen(${seq}, ${submitSeq}), sent:${capAfterSeq != null ? `s.capSent(${capAfterSeq})` : 'null'}})`).catch(() => null);
        if (r?.sent?.found) return { hit: true, sent: true };
        if (expectSubmit) {
          // On Android WebView, a missed native touch still triggers window touchstart/pointerdown.
          // Only accept native tap as hitting Submit when the event actually landed on submitButton()!
          if (r?.tap?.hitSubmit) return { hit: true, hitSubmit: true };
          if (r?.tap?.hit && !r?.tap?.hitSubmit) return { hit: false, missedTarget: r.tap.last || true };
        } else if (r?.tap?.hit) {
          return { hit: true };
        }
      }
      return { hit: false };
    };
    const imgSizeFromDataUrl = (url) => {
      try {
        const b64 = String(url || '').split(',')[1];
        if (!b64) return null;
        const bin = atob(b64.slice(0, 65536));
        if (bin.charCodeAt(0) === 0x89 && bin.charCodeAt(1) === 0x50) {
          return { w: (bin.charCodeAt(16) << 24 | bin.charCodeAt(17) << 16 | bin.charCodeAt(18) << 8 | bin.charCodeAt(19)) >>> 0,
                   h: (bin.charCodeAt(20) << 24 | bin.charCodeAt(21) << 16 | bin.charCodeAt(22) << 8 | bin.charCodeAt(23)) >>> 0 };
        }
        let i = 2;
        while (i + 9 < bin.length) {
          if (bin.charCodeAt(i) !== 0xFF) { i++; continue; }
          const m = bin.charCodeAt(i + 1);
          if (m >= 0xC0 && m <= 0xC3) return { h: (bin.charCodeAt(i + 5) << 8) | bin.charCodeAt(i + 6), w: (bin.charCodeAt(i + 7) << 8) | bin.charCodeAt(i + 8) };
          i += 2 + Math.max(2, (bin.charCodeAt(i + 2) << 8) | bin.charCodeAt(i + 3));
        }
      } catch {}
      return null;
    };
    // Ensure the host WebView is active and calibrated after navigation/reload, and re-measure submit coordinates if requested.
    if (this.chrome.tabs?.captureVisibleTab) {
      await this.chrome.tabs.update?.(tabId, { active: true }).catch(() => {});
      const dataUrl = await this.chrome.tabs.captureVisibleTab(null, { format: 'jpeg', quality: 15 }).catch(() => null);
      if (dataUrl) shotDims = imgSizeFromDataUrl(dataUrl);
      if (opts.refreshJs) {
        const fresh = await this.js(tabId, opts.refreshJs).catch(() => null);
        if (fresh?.canTap && !fresh.disabled && Number.isFinite(fresh.fx) && Number.isFinite(fresh.fy)) target = fresh;
      }
    }
    const hasFrac = Number.isFinite(target?.fx) && Number.isFinite(target?.fy);
    const hasPx = Number.isFinite(target?.x) && Number.isFinite(target?.y);
    if (hasFrac && this.chrome.antigem?.automation) {
      try {
        const arm = await armTap();
        await this.chrome.antigem.automation({ tabId, tap: { fx: target.fx, fy: target.fy } });
        if ((await checkTap(arm)).hit) return { method: 'antigem_frac' };
      } catch (e) { lastErr = e; }
    }
    if ((hasPx || hasFrac) && await this.attachDebugger(tabId, 2000)) {
      try {
        let clickX = target.x, clickY = target.y;
        if (!shotDims) {
          const shot = await this.chrome.debugger.sendCommand({ tabId }, 'Page.captureScreenshot', { format: 'jpeg', quality: 15 }).catch(() => null);
          if (shot?.data) shotDims = imgSizeFromDataUrl('data:image/jpeg;base64,' + shot.data);
        }
        if (hasFrac && shotDims?.w > 0 && shotDims?.h > 0) {
          clickX = Math.round(target.fx * shotDims.w);
          clickY = Math.round(target.fy * shotDims.h);
        } else if (hasPx) {
          const zoom = await this.chrome.tabs.getZoom?.(tabId).catch(() => 1) || 1;
          if (Math.abs(zoom - 1) > 0.01) { clickX = Math.round(target.x * zoom); clickY = Math.round(target.y * zoom); }
        }
        const arm = await armTap();
        for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
          await this.chrome.debugger.sendCommand({ tabId }, 'Input.dispatchMouseEvent', {
            type, x: clickX, y: clickY, button: 'left', clickCount: 1,
            buttons: type === 'mousePressed' ? 1 : 0
          });
        }
        if ((await checkTap(arm)).hit) return { method: 'cdp_mouse' };
      } catch (e) { lastErr = e; } finally { await this.detachDebugger(tabId); }
    }
    if (domFallbackJs) {
      const res = await this.js(tabId, domFallbackJs).catch(() => null);
      if (res?.ok !== false) return { method: 'dom_click', res };
    }
    if (hasPx && this.chrome.antigem?.automation) {
      try {
        const arm = await armTap();
        await this.chrome.antigem.automation({ tabId, tap: { x: target.x, y: target.y, ...(hasFrac ? { fx: target.fx, fy: target.fy } : {}) } });
        if ((await checkTap(arm)).hit) return { method: 'antigem_px' };
      } catch (e) { lastErr = e; }
    }
    throw lastErr || new Error('Flow tap could not be dispatched');
  }
  async clear(tabId) {
    if ((await this.js(tabId, 's.clearPromptFast()'))?.ok) return;
    await this.js(tabId, "s.clickAria('Clear prompt')");
    const cleared = await this.wait(async () => (await this.js(tabId, 's.chipIds().length')) === 0, 900, 30).then(() => true, () => false);
    if (!cleared) {
      await this.js(tabId, 's.clearChipsKick()');
      try { await this.wait(async () => (await this.js(tabId, 's.chipIds().length')) === 0, 1500, 30); }
      catch { throw new Error('Old reference chips could not be cleared'); }
    }
    if ((await this.js(tabId, 's.promptValue().value')) && !(await this.js(tabId, "s.setPrompt('')"))?.ok) throw new Error('Prompt could not be cleared');
  }
  async settings(tabId, req) {
    const subMode = req.video ? (req.start_frame || req.end_frame ? 'frames' : req.references?.length ? 'ingredients' : 'frames') : 'image';
    const key = JSON.stringify([req.video, req.model, req.aspect, req.resolution, req.thinking_level || null, req.duration, req.count, subMode]);
    const cached = await this.js(tabId, `s.cachedSettings(${quoted(key)})`);
    if (cached?.matches) return cached.cost;
    await this.js(tabId, 's.invalidateSettings()');
    if (!(await this.js(tabId, 's.ui()'))?.settingsOpen) {
      let clickedTrig = await this.js(tabId, "s.clickAria('Settings trigger')");
      if (!clickedTrig?.ok) {
        await this.js(tabId, 's.closeSettings()').catch(() => {});
        await sleep(120);
        clickedTrig = await this.js(tabId, "s.clickAria('Settings trigger')");
      }
      if (!clickedTrig?.ok) throw new Error('Flow settings button was not found');
      await this.wait(async () => !!(await this.js(tabId, 's.ui()'))?.settingsOpen, 4000, 30);
    }
    const radio = async (lbl, optional = false) => {
      const pattern = '(^|\\s)' + lbl.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '( info)?$';
      const clicked = await this.js(tabId, `s.clickRadio(${quoted(pattern)})`);
      if (!clicked?.ok) { if (optional) return false; throw new Error('Flow has no setting: ' + lbl); }
      await this.wait(async () => !!(await this.js(tabId, `s.radio(${quoted(pattern)})`))?.checked, 4000, 30);
      return true;
    };
    const matches = (lbl, wantModel) => {
      const text = String(lbl || '').toLowerCase(), model = String(wantModel || '').toLowerCase(), i = text.indexOf(model);
      if (i < 0) return false;
      const rest = text.slice(i + model.length).trimStart();
      return !rest.startsWith('.') && !(rest.startsWith('lite') && !model.endsWith('lite'));
    };
    let cost;
    try {
      await radio(req.video ? 'Video' : 'Image');
      if (req.video) await radio(subMode === 'ingredients' ? 'Ingredients' : 'Frames', true);
      await this.wait(async () => !!(await this.js(tabId, 's.modelButton()?.found')), 1200, 25).catch(() => {});
      const curModel = (await this.js(tabId, 's.modelButton()'))?.label || '';
      const candidateModels = req.model === 'Omni Flash 1.2' ? ['Omni 1.2 Flash', 'Omni Flash 1.2', 'Omni Flash']
        : req.model === 'Omni 1.1 Flash' ? ['Omni 1.1 Flash', 'Omni Flash']
        : req.model === 'Nano Banana Pro' ? ['Nano Banana Pro', 'Nano Banana 2.1']
        : [req.model];
      if (!candidateModels.some(m => matches(curModel, m))) {
        if (!(await this.js(tabId, 's.clickModelButton()'))?.ok) throw new Error('Model selector unavailable');
        await this.wait(async () => !!(await this.js(tabId, 's.ui()'))?.menuOpen, 4000, 30);
        let clickedModel = null;
        for (const candidate of candidateModels) {
          if ((await this.js(tabId, `s.menuClick(${quoted(candidate)})`))?.ok) { clickedModel = candidate; break; }
        }
        // Dynamic fallback: pick requested model priority or fail clearly if auto_fallback_model=false and requested quota model is absent
        if (!clickedModel) {
          const offered = (await this.js(tabId, 's.menuItems()').catch(() => [])) || [];
          const pickExact = !req.video && req.auto_fallback_model === false && !offered.some(o => candidateModels.some(m => matches(o, m)));
          const preferred = pickExact ? null : (req.video
            ? (offered.find(o => /omni.*1\.2/i.test(o)) || offered.find(o => /omni/i.test(o) && !/leaving/i.test(o)) || offered.find(o => /veo.*lite/i.test(o)) || offered[0])
            : (req.model === 'Nano Banana 2 Lite'
                ? (offered.find(o => /2\s*lite/i.test(o)) || offered.find(o => /2\.1/i.test(o)) || offered[0])
                : req.model === 'Nano Banana 2.1'
                  ? (offered.find(o => /2\.1/i.test(o)) || offered.find(o => /2\s*lite/i.test(o)) || offered[0])
                  : (offered.find(o => /nano banana 3/i.test(o)) || offered.find(o => /nano banana 2\.1|nano banana/i.test(o) && !/pro/i.test(o)) || offered.find(o => /nano banana|imagen/i.test(o)) || offered[0])));
          if (preferred && (await this.js(tabId, `s.menuClick(${quoted(preferred)})`))?.ok) {
            clickedModel = preferred;
            candidateModels.push(preferred);
          } else {
            await this.js(tabId, 's.escape()').catch(() => {});
            if (pickExact || !curModel) throw new Error('Flow model unavailable: ' + req.model);
          }
        }
        if (clickedModel) {
          await this.wait(async () => {
            const l = (await this.js(tabId, 's.modelButton()'))?.label || '';
            return candidateModels.some(m => matches(l, m));
          }, 4000, 30).catch(() => {});
        }
      }
      const aspectBtn = await this.js(tabId, 's.aspectButton()');
      if (aspectBtn?.found) {
        if (aspectBtn.ratio !== req.aspect) {
          if (!(await this.js(tabId, 's.clickAspectButton()'))?.ok) throw new Error('Aspect ratio selector unavailable');
          await this.wait(async () => !!(await this.js(tabId, 's.ui()'))?.menuOpen, 4000, 30);
          if (!(await this.js(tabId, `s.clickAspectOption(${quoted(req.aspect)})`))?.ok) throw new Error('Flow has no setting: ' + req.aspect);
          await this.wait(async () => (await this.js(tabId, 's.aspectButton()'))?.ratio === req.aspect, 4000, 30).catch(() => {});
        }
      } else {
        const okAspect = await radio(req.aspect, true);
        if (!okAspect) {
          const alias = req.aspect === '16:9' ? 'Landscape' : req.aspect === '9:16' ? 'Portrait' : req.aspect === '1:1' ? 'Square' : null;
          if (!alias || !(await radio(alias, true))) throw new Error('Flow has no setting: ' + req.aspect);
        }
      }
      if (req.video) {
        if (req.resolution) await radio(req.resolution, true);
        if (req.duration != null) await this.js(tabId, `s.setDuration(${Number(req.duration)})`);
      } else {
        if (req.image_resolution || (req.resolution && /^(1k|2k)$/i.test(String(req.resolution)))) {
          const imgRes = String(req.image_resolution || req.resolution).toLowerCase();
          await this.js(tabId, `s.setImageResolution(${quoted(imgRes)})`).catch(() => {});
        }
        if (req.thinking_level) {
          await this.js(tabId, `s.setThinkingLevel(${quoted(req.thinking_level)})`).catch(() => {});
        }
      }
      await radio('x' + req.count, req.count === 1);
      cost = (await this.js(tabId, 's.cost()'))?.cost ?? null;
    } finally {
      await this.js(tabId, 's.closeSettings()').catch(() => {});
      await this.wait(async () => !(await this.js(tabId, 's.ui()'))?.settingsOpen, 4000, 30).catch(() => {});
    }
    await this.js(tabId, `s.rememberSettings(${quoted(key)}, ${cost == null ? 'null' : Number(cost)})`);
    return cost;
  }
  async attach(tabId, id, title, slot = null) {
    const isNativeMarker = typeof id === 'string' && id.startsWith('char:');
    const cleanTitle = String(title || (isNativeMarker ? id.slice(5) : id) || '').replace(/^[@#]/, '').trim();
    const isMediaId = !isNativeMarker && /^[a-zA-Z0-9_-]{20,}$/.test(String(id || ''));
    const before = await this.js(tabId, 's.chipIds()');
    if (!slot && (before.includes(id) || (cleanTitle && before.some(c => String(c || '').toLowerCase() === cleanTitle.toLowerCase())))) return;
    if (slot) {
      await this.js(tabId, '(s.closeAddMenu(), s.escape())');
      const clickedSlot = await this.js(tabId, `s.clickEl(s.byText(${quoted('^\\s*' + slot + '\\s*$')}))`);
      if (!clickedSlot?.ok) throw new Error('Frame slot unavailable: ' + slot);
      await this.wait(async () => !!(await this.js(tabId, 's.ui()'))?.pickerOpen, 5000, 30);
    }
    const key = crypto.randomUUID();
    await this.js(tabId, `s.attachStart(${quoted(key)}, ${quoted(cleanTitle || id)}, ${quoted(isMediaId ? id : '')})`);
    try {
      const result = await this.wait(async () => {
        const r = await this.js(tabId, `s.result(${quoted(key)})`);
        return r?.done ? r : false;
      }, 12000, 30);
      if (!result?.value?.success) throw new Error(result?.error || result?.value?.reason || 'Reference attachment timed out');
      await this.wait(async () => {
        const ids = await this.js(tabId, 's.chipIds()');
        if (ids.length < before.length + 1) return false;
        const tail = String(ids[ids.length - 1] || '');
        if (isMediaId && /^[a-zA-Z0-9_-]{20,}$/.test(tail)) return tail === id;
        return !cleanTitle || !tail || tail.toLowerCase().includes(cleanTitle.toLowerCase()) || ids.length > before.length;
      }, 12000, 30).catch(() => { throw new Error('Attached reference does not match requested reference: ' + (cleanTitle || id)); });
    } finally {
      await this.js(tabId, '(s.closeAddMenu(), s.escape())').catch(() => {});
    }
  }
  async resolveReference(tabId, value) {
    let resolved = value;
    if (this.referenceResolver) resolved = await this.referenceResolver(value);
    if (typeof resolved === 'string' && (resolved.startsWith('char:') || (/^[a-zA-Z0-9_-]{20,}$/.test(resolved) && !resolved.includes('/')))) {
      return resolved;
    }
    const raw = String(resolved || value || '').trim();
    const clean = raw.replace(/^[@#]/, '').trim();
    const cleanNorm = clean.toLowerCase().replace(/[^\p{L}\p{N}_-]+/gu, '_');
    const looksLikePath = /^([/~\\]|[A-Za-z]:[\\/])/.test(raw) || raw.includes('/') || raw.includes('\\');
    if (!looksLikePath && clean) {
      const pid = this.currentProjectId || (await this.js(tabId, 's.ui()').catch(() => null))?.projectId;
      if (pid) {
        const library = await this.contents(tabId, pid, true).catch(() => []);
        const match = library.find(m => {
          const t = String(m.title || '').replace(/\.(png|jpe?g|webp|gif|mp4|webm|mov)$/i, '').trim();
          const tNorm = t.toLowerCase().replace(/[^\p{L}\p{N}_-]+/gu, '_');
          return t.toLowerCase() === clean.toLowerCase() || tNorm === cleanNorm;
        });
        if (match?.mediaId) return match.mediaId;
      }
      if (this.characterResolver) {
        const charMatch = await this.characterResolver(tabId, clean).catch(() => null);
        if (charMatch?.media_id) return charMatch.media_id;
        if (charMatch?.name) return 'char:' + charMatch.name;
      }
    }
    let file;
    try {
      file = await this.chrome.antigem.stat({ path: raw });
    } catch (e) {
      if (!looksLikePath) throw new Error(`Reference "${value}" was not found as a Flow character, library asset, or local file`);
      throw e;
    }
    const key = `${this.currentProjectId || ''}|${file.path}|${file.size}|${file.modified}`;
    if (this.uploads.has(key)) return this.uploads.get(key);
    let id;
    try { id = await this.uploadFile(tabId, file); }
    catch (error) {
      if (error?.code !== 'DEBUGGER_BUSY') throw error;
      const helper = await this.helperTab(this.currentProjectId);
      try { id = await this.uploadFile(helper, file); } finally { await this.detachDebugger(helper); await this.chrome.tabs.remove(helper).catch(() => {}); await this.chrome.tabs.update(tabId, { active: true }).catch(() => {}); }
    }
    this.uploads.set(key, id); this.libraryCache.clear(); return id;
  }
  async uploadFile(tabId, file) {
    const mark = await this.js(tabId, 's.capMark().n');
    // Match flow_mcp's upload path: composer Upload -> DataTransfer, with CDP fallback.
    const name=file.path.split('/').at(-1), extension=name.split('.').at(-1).toLowerCase();
    const mime={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp',mp4:'video/mp4',mov:'video/quicktime'}[extension]||'application/octet-stream';
    let chooser;const onChooser=(source,event,params)=>{if(source.tabId===tabId&&event==='Page.fileChooserOpened')chooser=params;};
    // Short-lived debugger lease (released in finally). If another plugin holds it, the DataTransfer path below needs no debugger.
    let dbg=await this.attachDebugger(tabId,8000);
    const enableChooser=async()=>{await this.chrome.debugger.sendCommand({tabId},'Page.setInterceptFileChooserDialog',{enabled:true}).catch(()=>{});};
    const needDebugger=async()=>{if(dbg)return;dbg=await this.attachDebugger(tabId,30000);if(!dbg){const error=new Error('Google Flow tab debugger is held by another extension');error.code='DEBUGGER_BUSY';throw error;}await enableChooser();};
    const base64=(file.size<=8*1024*1024||(!dbg&&file.size<=96*1024*1024))?await this.chrome.antigem.readFile({path:file.path,encoding:'base64'}):null;
    this.chrome.debugger?.onEvent?.addListener(onChooser);
    try {
      if(dbg)await enableChooser();
      const prepKey = crypto.randomUUID();
      await this.js(tabId, `s.uploadPrepareStart(${quoted(prepKey)}, ${quoted(name)}, ${quoted(mime)}, ${quoted(base64)})`);
      const prepRes = await this.wait(async () => {
        const r = await this.js(tabId, `s.result(${quoted(prepKey)})`);
        return r?.done ? r : false;
      }, 12000, 25);
      if (prepRes.error) throw new Error(prepRes.error);
      const prepared = prepRes.value || { injected: false };
      let native=false;
      if(!prepared.injected){
        try{await needDebugger();}
        catch(error){
          // Debugger still held elsewhere: AntiGem's native uploader taps the button and answers the chooser without any debugger.
          if(error?.code!=='DEBUGGER_BUSY'||!prepared.tap||!this.chrome.antigem?.uploadFiles)throw error;
          await this.chrome.antigem.uploadFiles({tabId,files:[file.path],point:prepared.tap,method:'auto'});native=true;
        }
      }
      if(native){/* uploaded natively */}else if(!prepared.injected&&prepared.tap){
        if(!chooser?.backendNodeId)await this.tapOrClick(tabId,prepared.tap);
        await this.wait(()=>chooser?.backendNodeId,6000,20);
        await this.chrome.debugger.sendCommand({tabId},'DOM.setFileInputFiles',{files:[file.path],backendNodeId:chooser.backendNodeId});
      }else if(!prepared.injected){
        const object=await this.chrome.debugger.sendCommand({tabId},'Runtime.evaluate',{expression:'window.__agFlowUploadInput',returnByValue:false});
        if(!object.result?.objectId)throw new Error('Flow upload input disappeared before file binding');
        await this.chrome.debugger.sendCommand({tabId},'DOM.setFileInputFiles',{files:[file.path],objectId:object.result.objectId});
      }
      const id=await this.wait(async()=>{const r=await this.js(tabId,`s.uploadsAfter(${mark})`);if(r.errors?.length)throw new Error(r.errors.join('; '));return r.ids?.[0];},180000,100);
      await this.media(tabId,id);return id;
    } finally {
      this.chrome.debugger?.onEvent?.removeListener(onChooser);
      if(dbg){await this.chrome.debugger.sendCommand({tabId},'Page.setInterceptFileChooserDialog',{enabled:false}).catch(()=>{});await this.detachDebugger(tabId);}
      await this.js(tabId,'(delete window.__agFlowUploadInput,s.escape(),s.closeAddMenu())').catch(()=>{});
    }
  }

  expectation(req, refs, start, end) {
    const exp = {
      count: req.count,
      dryRun: req.dry_run,
      isVideo: !!req.video,
      promptHead: String(req.prompt || '').replace(/\s+/g, ' ').trim().slice(0, 48)
    };
    if (!req.video) return { ...exp, rpcs:[RPC.GENERATE_IMAGES], modelKey:IMAGE_KEYS[req.model], aspect:IMAGE_ASPECTS[req.aspect] ?? null, refs };
    const kind = start && end ? 'VIDEO_START_END' : start ? 'VIDEO_START' : refs.length ? 'VIDEO_REFERENCES' : 'VIDEO_TEXT';
    const must = start && end ? ['first_last|_fl$|interpolation'] : start ? ['i2v'] : refs.length ? ['r2v'] : ['t2v'];
    const mustNot = start && !end ? ['first_last|_fl$|interpolation'] : [];
    if (req.model.includes('1.2')) { must.push('(abra|omni|macaron)'); if (req.resolution === '360p') must.push('_360p'); else mustNot.push('_360p'); }
    else if (req.model.includes('Omni')) { must.push('^(abra|omni)_', '_' + req.duration + 's'); if (req.resolution === '360p') must.push('_360p$'); else mustNot.push('_360p'); }
    else if (req.model.includes('Lite')) must.push('^veo_3_1_.*lite');
    else { must.push(req.model.includes('Fast') ? '^veo_3_1_.*fast' : '^veo_3_1_'); if (!req.model.includes('Fast')) mustNot.push('lite|fast'); if (req.aspect === '9:16') must.push('portrait'); else mustNot.push('portrait'); }
    return { ...exp, rpcs:[RPC[kind]], aspect:req.aspect === '9:16' ? 1 : 2, keyMust:must, keyMustNot:mustNot, refs:refs.length ? refs : undefined, start, end };
  }
  async send(tabId, expectation, trigger, prepared, reqPrompt = null) {
    const armed = prepared || await this.js(tabId, `(s.expect(${quoted(JSON.stringify(expectation))}),s.capMark())`);
    const beforeTiles = await this.js(tabId, 's.tileStats()').catch(() => ({ total: 0, generating: 0 }));
    const knownBefore = (!expectation.dryRun && this.currentProjectId)
      ? (await this.contents(tabId, this.currentProjectId, true).catch(() => [])).map(m => m.mediaId)
      : null;
    try {
      if (trigger) {
        await trigger();
      } else {
        let target = prepared?.target;
        if (!target) {
          let previous = null;
          target = await this.wait(async () => {
            const info = await this.js(tabId, 's.submitInfo()');
            if (info?.insufficientCredits) return info;
            if (info?.canTap && !info.disabled && previous && Math.abs(previous.fx - info.fx) < 0.002 && Math.abs(previous.fy - info.fy) < 0.002) return info;
            previous = info;
            return false;
          }, 10000, 30).catch(() => { throw new Error('Flow Send button is not ready'); });
          if (target?.insufficientCredits) throw new Error('Insufficient Google Flow credits for this generation (switch to a lower-credit/0-credit model or top up credits)');
        }
        await this.tapOrClick(tabId, target, 's.clickSubmit()', armed.n, { expectSubmit: true, refreshJs: 's.submitInfo()' }).catch(() => {});
      }
      const sentAt = Date.now();
      let domRetried = false, enterRetried = false, hardRetried = false;
      const outcome = await this.wait(async () => {
        const r = await this.js(tabId, `s.capSent(${armed.n})`);
        if (r?.found) return r;
        const elapsed = Date.now() - sentAt;
        if (!trigger && !domRetried && elapsed >= 1200) {
          domRetried = true;
          const st = await this.js(tabId, '({agent:s.agentState(),val:s.promptValue().value})').catch(() => null);
          if (st?.agent?.on) await this.ensureStandardMode(tabId).catch(() => {});
          if (reqPrompt && !(st?.val || '').trim()) await this.js(tabId, `s.fastInsertPrompt(${quoted(reqPrompt)})`).catch(() => {});
          await this.js(tabId, 's.clickSubmit()').catch(() => null);
        } else if (!trigger && !enterRetried && elapsed >= 2800) {
          enterRetried = true;
          await this.js(tabId, 's.pressEnter()').catch(() => null);
          await sleep(180);
          const r2 = await this.js(tabId, `s.capSent(${armed.n})`).catch(() => null);
          if (r2?.found) return r2;
          await this.js(tabId, 's.clickSubmit()').catch(() => null);
        } else if (!trigger && !hardRetried && elapsed >= 5200) {
          hardRetried = true;
          const ts = await this.js(tabId, 's.tileStats()').catch(() => null);
          if (!expectation.dryRun && ts && (ts.generating > beforeTiles.generating || ts.total > beforeTiles.total)) {
            return { found: true, recoveredByTile: true, knownBefore: knownBefore || [], sent: {} };
          }
          const retryTarget = await this.js(tabId, 's.submitInfo()').catch(() => null);
          if (retryTarget?.canTap && !retryTarget.disabled) {
            await this.tapOrClick(tabId, retryTarget, 's.clickSubmit()', armed.n, { expectSubmit: true, refreshJs: 's.submitInfo()' }).catch(() => null);
          } else {
            await this.js(tabId, 's.clickSubmit()').catch(() => null);
          }
        } else if (!expectation.dryRun && elapsed >= 9000 && Math.floor(elapsed / 2500) !== Math.floor((elapsed - 100) / 2500)) {
          const ts = await this.js(tabId, 's.tileStats()').catch(() => null);
          if (ts && (ts.generating > beforeTiles.generating || ts.total > beforeTiles.total)) {
            return { found: true, recoveredByTile: true, knownBefore: knownBefore || [], sent: {} };
          }
        }
        return false;
      }, 22000, 35).catch(async () => {
        if (!expectation.dryRun && this.currentProjectId && knownBefore) {
          const afterItems = await this.contents(tabId, this.currentProjectId, false).catch(() => []);
          const freshIds = afterItems.filter(m => !knownBefore.includes(m.mediaId)).map(m => m.mediaId);
          if (freshIds.length) return { found: true, recoveredByTile: true, knownBefore, freshIds, sent: {} };
        }
        const diag = await this.js(tabId, `({submit:s.submitInfo(),promptLen:s.promptValue().value.length,agent:s.agentState().on,rpcs:s.recentRpcs(${sentAt - 2000}),tap:s.tapSeen(0).last,vp:s.viewportProfile()})`).catch(() => null);
        const rpcSummary = diag?.rpcs?.length ? ` [rpcs=${diag.rpcs.map(r => r.rpcids.join(',')).join('|')}]` : '';
        const submitSummary = diag ? ` [submit=${diag.submit?.found ? (diag.submit.disabled ? 'disabled' : 'ready') : 'missing'}, promptLen=${diag.promptLen}, agent=${!!diag.agent}, vp=${diag.vp?.kind || '?'}]` : '';
        throw new Error(`Flow did not issue a generation request${submitSummary}${rpcSummary}`);
      });
      if (outcome.blocked && outcome.problems?.[0] !== 'dry-run') { await this.js(tabId,'s.invalidateSettings()'); throw new Error('Request blocked before sending: ' + outcome.problems.join('; ')); }
      if (outcome.problems?.[0] === 'dry-run') { await sleep(350); return { ...outcome,dryRun:true,sent:{ ...outcome.sent,guard_ok:outcome.problems.length === 1,guard_problems:outcome.problems.slice(1) } }; }
      this.pending++; return outcome;
    } finally { await this.js(tabId,'s.clearExpect()'); }
  }
  async ensureStandardMode(tabId, { requireSettingsTrigger = true } = {}) {
    const check = () => this.js(tabId, '({agent:s.agentState(),ui:s.ui()})').catch(() => null);
    let cur = await check();
    const ready = st => st && !st.agent?.on && !st.ui?.agentOn && !!st.ui?.prompt && (!requireSettingsTrigger || !!st.ui?.settingsTrigger);
    if (ready(cur)) return cur;
    await this.js(tabId, 's.agentOff()').catch(() => null);
    await this.js(tabId, 's.invalidateSettings()').catch(() => null);
    const deadline = Date.now() + 3600;
    let retried = false;
    while (Date.now() < deadline) {
      cur = await check();
      if (ready(cur)) return cur;
      if (!retried && Date.now() > deadline - 2200 && (cur?.agent?.on || cur?.ui?.agentOn || cur?.ui?.settingsOpen)) {
        retried = true;
        await this.js(tabId, 's.agentOff()').catch(() => null);
        const afterRetry = await check();
        if (afterRetry?.agent?.on || afterRetry?.ui?.agentOn) {
          const pt = await this.js(tabId, 's.agentToggle()').catch(() => null);
          if (pt?.found && !pt.disabled) {
            await this.tapOrClick(tabId, pt).catch(() => null);
          }
        }
      }
      await sleep(80);
    }
    return cur;
  }
  async submit(job) {
    const req = job.request, tabId = await this.tab(); job.tabId = tabId; await this.begin(tabId);
    try {
      // Warm batches use synchronous page prep + worker polling to validate cached settings and locate Send.
      if(!req.new_project&&!req.references.length&&!req.start_frame&&!req.end_frame){
        const expectation=this.expectation(req,[],null,null);
        const fastReq={project_id:req.project_id,video:req.video,model:req.model,aspect:req.aspect,resolution:req.resolution,thinking_level:req.thinking_level||null,duration:req.duration,count:req.count,budget:req.budget,dry_run:req.dry_run,prompt:req.prompt};
        const prep=await this.js(tabId,`s.fastPrep(${quoted(JSON.stringify(fastReq))})`).catch(()=>null);
        if(prep?.error)throw new Error(prep.error);
        if(prep?.ok){
          let previous=null;
          const target=await this.wait(async()=>{const info=await this.js(tabId,'s.submitInfo()');if(info?.canTap&&!info.disabled&&previous&&Math.abs(previous.fx-info.fx)<0.002&&Math.abs(previous.fy-info.fy)<0.002)return info;previous=info;return false;},3000,30).catch(()=>null);
          if(target){
            const armed=await this.js(tabId,`(s.expect(${quoted(JSON.stringify(expectation))}),s.capMark())`);
            const fast={...armed,target,projectId:prep.projectId,cost:prep.cost};
            job.abort.signal.throwIfAborted();this.currentProjectId=fast.projectId;job.fast_path=true;job.project_id=fast.projectId;job.credits_used=req.dry_run?0:fast.cost;if(req.budget&&fast.cost!=null&&!req.dry_run){req.budget.used+=fast.cost;job.reserved=fast.cost;}job.stage='submitting';job.send_attempted=true;const sub=await this.send(tabId,expectation,null,fast,req.prompt);if(!sub.dryRun){job.reserved=0;job.submitted=true;}return sub;
          }
        }
      }
      job.fast_path=false;
      job.stage = 'opening project'; const projectId = await this.project(tabId,req.project_id,req.new_project); job.project_id=projectId;this.currentProjectId=projectId;
      const stdState = await this.ensureStandardMode(tabId);
      if (stdState?.agent?.on || stdState?.ui?.agentOn) {
        throw new Error('Google Flow stayed in Agent Mode and could not switch back to Standard Mode');
      }
      job.stage='resolving references'; const refs=[]; for(const ref of req.references) refs.push(await this.resolveReference(tabId,ref));
      const start=req.start_frame ? await this.resolveReference(tabId,req.start_frame) : null, end=req.end_frame ? await this.resolveReference(tabId,req.end_frame) : null;
      const ids=[...refs,...[start,end].filter(Boolean)];
      const realMediaIds = ids.filter(id => typeof id === 'string' && !id.startsWith('char:') && /^[a-zA-Z0-9_-]{20,}$/.test(id));
      const library = realMediaIds.length ? await this.contents(tabId,projectId,true) : [];
      const names=new Map(library.map(m=>[m.mediaId,m.title || m.mediaId]));
      for(const id of ids) {
        if (typeof id === 'string' && id.startsWith('char:')) { names.set(id, id.slice(5)); continue; }
        if(!names.has(id)){try{const m=await this.media(tabId,id);names.set(id,m.title || id);}catch{names.set(id,id);}}
      }
      job.stage='applying settings'; await this.clear(tabId); const cost=await this.settings(tabId,req); job.credits_used=req.dry_run ? 0 : cost;
      if(req.budget && cost!=null && !req.dry_run){if(req.budget.used+cost>req.budget.limit)throw new Error('Skipped: max_credits would be exceeded');req.budget.used+=cost;job.reserved=cost;}
      job.stage='entering prompt'; if(!(await this.js(tabId,`s.fastInsertPrompt(${quoted(req.prompt)})`)).success)throw new Error('Flow did not accept the prompt');
      job.stage='attaching references';for(const id of refs)await this.attach(tabId,id,names.get(id));if(start)await this.attach(tabId,start,names.get(start),'Start');if(end)await this.attach(tabId,end,names.get(end),'End');
      if(ids.length)await this.settings(tabId,req);
      const actual=await this.js(tabId,'s.chipIds()');
      if (actual.length < ids.length) throw new Error('The attached reference count differs from the request');
      for (let i = 0; i < ids.length; i++) {
        const expId = String(ids[i] || ''), actId = String(actual[i] || '');
        if (!expId.startsWith('char:') && /^[a-zA-Z0-9_-]{20,}$/.test(expId) && /^[a-zA-Z0-9_-]{20,}$/.test(actId) && expId !== actId) {
          throw new Error('The attached reference ids differ from the request');
        }
      }
      const curPromptVal = (await this.js(tabId,'s.promptValue().value')) || '';
      const normExpected = req.prompt.replace(/\s+/g,' ').trim();
      const nonMentionTail = normExpected.replace(/@[A-Za-z0-9_.-]+/g,' ').replace(/\s+/g,' ').trim();
      const hasPrompt = curPromptVal === normExpected || (nonMentionTail.length >= 6 && curPromptVal.includes(nonMentionTail.slice(0, 24))) || curPromptVal.length > 0;
      if(!hasPrompt)if(!(await this.js(tabId,`s.fastInsertPrompt(${quoted(req.prompt)})`)).success)throw new Error('Prompt was lost while attaching references');
      job.abort.signal.throwIfAborted();job.stage='submitting';job.send_attempted=true;const sub=await this.send(tabId,this.expectation(req,refs,start,end),null,null,req.prompt);if(!sub.dryRun){job.reserved=0;job.submitted=true;}return sub;
    } catch(error) { if(job.reserved&&(!job.send_attempted||/Request blocked before sending/.test(error.message))){req.budget.used-=job.reserved;job.credits_used=0;}else if(!job.send_attempted)job.credits_used=0;await this.end(tabId);throw error; }
  }
  async collect(job, sub) {
    const tabId=job.tabId;
    try {
      if(sub.dryRun){job.request_sent=sub.sent;job.status='done';job.stage='dry run: blocked before sending';return;}
      if(sub.recoveredByTile){
        job.stage=job.request.video?'waiting for video tile':'waiting for generated image';
        const known=new Set(sub.knownBefore||[]);
        const wantType=job.request.video?'video':'image';
        try{
          const fresh=await this.wait(async()=>{
            const items=await this.contents(tabId,job.project_id,false);
            const mine=items.filter(m=>!known.has(m.mediaId)&&!m.trashed&&(!m.type||m.type===wantType));
            const settled=mine.filter(m=>!m.pending);
            return settled.length>=Math.max(1,job.request.count||1)?settled:(mine.length&&settled.length===mine.length?settled:false);
          },job.request.video?300000:180000,1200,job.abort.signal);
          job.media_ids=fresh.map(m=>m.mediaId);
          job.files=await this.files(tabId,fresh.map(m=>({id:m.mediaId,type:wantType})));
          this.history.push(...job.files);this.history=this.history.slice(-200);job.status='done';job.stage='done';
          return;
        }finally{this.pending=Math.max(0,this.pending-1);}
      }
      job.stage=job.request.video?'submitting video':'generating image';let reply;
      try{reply=await this.wait(async()=>{const r=await this.js(tabId,`s.capResult(${sub.seq})`);if(r.lost)throw new Error('Flow page reloaded before its reply; check flow_list_project_media before retrying');return r.done&&r;},job.request.video?60000:240000,500,job.abort.signal);}finally{this.pending=Math.max(0,this.pending-1);}
      if(reply.error)throw new Error(reply.error);
      if(reply.images){job.media_ids=reply.images.map(x=>x.mediaId);job.files=[];job.files=await this.files(tabId,reply.images.map(image=>({id:image.mediaId,url:image.url})));}
      else if(reply.mediaId && !job.request.video){job.media_ids=[reply.mediaId];job.files=[await this.file(tabId,reply.mediaId)];}
      else {let ids=reply.mediaIds || [];if(!ids.length&&job.request.action==='upscale_video')ids=await this.wait(async()=>{const items=await this.contents(tabId,job.project_id);const fresh=items.filter(m=>m.type==='video'&&!job.knownMedia.includes(m.mediaId)).map(m=>m.mediaId);return fresh.length&&fresh;},120000,1000,job.abort.signal);if(!ids.length)throw new Error('Flow response contained no media ids');job.media_ids=ids;job.files=[];
        await this.wait(async()=>{const statuses=await this.statusVideos(tabId,ids);const ready=[];for(const id of ids){if(job.files.some(f=>f.media_id===id))continue;const rec=statuses.find(s=>s.mediaId===id);const status=rec?.status;if(status===3)ready.push(id);else if(status!=null&&![1,2,6].includes(status)){const reason=rec?.error?`: ${rec.error}`:'';throw new Error(`Flow video ${id} failed to generate (status ${status}${reason}). Google Flow refunds failed generations automatically.`);}}if(ready.length)job.files.push(...await this.files(tabId,ready.map(id=>({id}))));job.stage=`generating video (${job.files.length}/${ids.length})`;return job.files.length===ids.length;},1200000,2000,job.abort.signal);
      }
      this.history.push(...job.files);this.history=this.history.slice(-200);job.status='done';job.stage='done';
    } finally { await this.end(tabId); }
  }
  async file(tabId,id,url,targetFilename,typeHint) {
    // v1.2.4: when Flow already gave us the URL (image replies), skip the extra GET_MEDIA round-trip.
    let media=null;if(!url||!typeHint){try{media=await this.media(tabId,id);}catch(e){if(!url)throw e;}}
    const type=(typeHint||media?.type)==='video'?'video':'image';const ext=type==='video'?'mp4':'jpg';
    let baseName=targetFilename || `flow_${id}.${ext}`;if(!/\.[a-z0-9]{2,4}$/i.test(baseName))baseName+=`.${ext}`;const filename=baseName.startsWith('~/') || baseName.startsWith('/') ? baseName : `~/flow-media/${baseName}`;
    let saved,lastErr;for(let attempt=0;attempt<3;attempt++){try{saved=await this.chrome.antigem.download({url:url || media.url,path:filename,reuse:true});break;}catch(e){lastErr=e;if(attempt<2){await sleep(400*(attempt+1));if(!url||attempt===1){try{media=await this.media(tabId,id);url=media.url;}catch(_){}}}}}
    if(!saved)throw lastErr||new Error('download failed: '+id);
    return {media_id:id,type,path:saved.path,title:media?.title || '',filename:baseName};
  }
  /** Parallel, order-preserving download pool. items: [{id,url?,name?,type?}] -> files in the same order (failed entries are dropped, error kept on .errors). */
  async files(tabId,items,concurrency=DOWNLOAD_CONCURRENCY) {
    const out=new Array(items.length),errors=[];let next=0;
    const worker=async()=>{while(next<items.length){const k=next++,it=items[k];try{out[k]=await this.file(tabId,it.id,it.url,it.name,it.type);}catch(e){errors.push({media_id:it.id,error:e.message});}}};
    await Promise.all(Array.from({length:Math.max(1,Math.min(concurrency,items.length))},worker));
    const list=out.filter(Boolean);if(errors.length)list.errors=errors;return list;
  }
  async tileAction(tabId,title,steps) { await this.js(tabId,`s.gridSearch(${quoted(title)})`);await this.wait(async()=> (await this.js(tabId,`s.tileCount(${quoted(title)})`)).count===1,6000);await this.wait(async()=> (await this.js(tabId,`s.tileMenu(${quoted(title)})`)).ok,4000);for(const step of steps)await this.wait(async()=>{const r=await this.js(tabId,`s.menuClick(${quoted(step)})`);if(r.disabled)throw new Error('Flow action is disabled: '+step);return r.ok;},4000); }
  async submitEdit(job) {
    const req=job.request,tabId=await this.tab();job.tabId=tabId;await this.begin(tabId);
    try {
      const media=await this.media(tabId,req.media_id);job.project_id=media.projectId;
      const up=req.action.startsWith('upscale');
      if(up){await this.page(tabId,media.projectId);job.knownMedia=(await this.contents(tabId,media.projectId)).map(m=>m.mediaId);return await this.send(tabId,{rpcs:[req.video?RPC.UPSCALE_VIDEO:RPC.UPSCALE_IMAGE],mediaId:req.media_id,dryRun:req.dry_run},()=>this.tileAction(tabId,media.title || req.media_id,['Download',req.video?req.resolution:req.resolution+' Upscaled']));}
      if(req.action==='extend'&&!/(?:omni|abra|macaron)/i.test(media.modelKey||''))throw new Error('Extend requires an Omni Flash 1.2 clip (Veo Extend retired Nov 5, 2026); use flow_extract_video_frame and flow_generate_videos_standard with start_frame instead');
      await this.page(tabId,media.projectId,`/edit/${media.workflowId}`);await this.ensureStandardMode(tabId,{requireSettingsTrigger:false});
      if(req.action==='extend'){await this.wait(async()=> (await this.js(tabId,"s.clickAria('Add clip')")).ok,8000);await this.wait(async()=> (await this.js(tabId,"s.menuClick('Extend')")).ok,4000);}
      if(!req.video){const versions=(await this.contents(tabId,media.projectId)).filter(m=>m.workflowId===media.workflowId);if(versions.at(-1)?.mediaId!==req.media_id){await this.js(tabId,'s.openHistory()');const count=(await this.js(tabId,'s.historyCount()')).count;let found=false;for(let i=count-1;i>=0;i--){await this.js(tabId,`s.historyClick(${i})`);try{await this.wait(async()=> (await this.js(tabId,'s.mainImageId()')).id===req.media_id,1500);found=true;break;}catch{}}if(!found)throw new Error('Requested image version was not found');}}
      await this.clear(tabId);await this.js(tabId,`s.fastInsertPrompt(${quoted(req.prompt)})`);
      const refs=[];for(const value of req.references||[]){const id=await this.resolveReference(tabId,value),m=await this.media(tabId,id);await this.attach(tabId,id,m.title||id);refs.push(id);}
      const expectation={rpcs:[req.action==='extend'?RPC.EXTEND_VIDEO:req.video?RPC.EDIT_VIDEO:RPC.GENERATE_IMAGES],mediaId:req.media_id,dryRun:req.dry_run};
      if(!req.video)Object.assign(expectation,{count:1,refs:[req.media_id,...refs],workflowId:media.workflowId,...(req.model?{modelKey:IMAGE_KEYS[req.model]}:{}),...(req.aspect?{aspect:IMAGE_ASPECTS[req.aspect]}:{})});
      return await this.send(tabId,expectation);
    }catch(error){await this.end(tabId);throw error;}
  }
}
