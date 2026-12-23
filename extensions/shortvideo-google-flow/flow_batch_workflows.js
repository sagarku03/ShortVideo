// Flow workflows adapted from the Chrome flow_mcp bridge. All page work uses the shared WebView APIs.
import { analyzeAndBreakdownScript, setLocalAssetIndex } from './flow_script_storyboard_parser.js';
import { IMAGE_MODELS, VIDEO_MODELS, IMAGE_QUOTA_CHAIN, ALL_IMAGE_ASPECTS } from './flow_browser_client.js';
import { remodifyPromptForSafety, recordFlowProvenance } from './flow_agent_controller.js';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const WORKFLOW_QUOTA_RE=/\b(quota|limit reached|daily limit|usage limit|generation limit|too many requests|rate limit|resource_exhausted|429|out of credits|insufficient credits|not enough credits|credits? exhausted|exceeded.*limit|returned error \[?8\b)\b|Flow model unavailable:/i;
const handleOf=value=>String(value||'').replace(/^[@#]/,'').trim().toLowerCase().replace(/[^\p{L}\p{N}_-]+/gu,'_');
const safeName=value=>String(value||'output').replace(/[\\/:*?"<>|]/g,'_').replace(/^\.+/,'').slice(0,120)||'output';
export function createFlowWorkflows({chrome,client,execute,jobs,enqueue,normalize,awaitJobs,snapshot}) {
  let registryPromise;
  const registry=()=>registryPromise ||= chrome.storage.local.get({characters:{}}).then(r=>r.characters);
  const remember=async entry=>{const data=await registry();data[entry.project_id+':'+entry.handle]=entry;await chrome.storage.local.set({characters:data});return entry;};
  client.referenceResolver=async value=>{
    if(typeof value!=='string')throw new Error('Reference must be a media ID, handle or local path');
    const h = handleOf(value);
    const data=Object.values(await registry()).filter(c=>c.handle===h||handleOf(c.name)===h);
    if(data.length===1)return data[0].media_id||('char:'+(data[0].name||data[0].handle));
    if(data.length>1){const project=client.currentProjectId;const exact=data.find(c=>c.project_id===project)||data[0];if(exact)return exact.media_id||('char:'+(exact.name||exact.handle));}
    return value;
  };
  client.characterResolver=async(tabId,name)=>{
    const want=handleOf(name);
    if(!want)return null;
    const list=await characters({scan_menu:false}).catch(()=>[]);
    let hit=list.find(c=>handleOf(c.handle||c.name)===want);
    if(!hit){
      const full=await characters({scan_menu:true}).catch(()=>[]);
      hit=full.find(c=>handleOf(c.handle||c.name)===want);
    }
    return hit||null;
  };
  function workflow(kind,args,run) {
    const job={job_id:crypto.randomUUID().slice(0,8),type:'workflow',kind,status:'queued',stage:'queued',request:args,abort:new AbortController(),files:[],media_ids:[],child_job_ids:[],credits_used:0};
    jobs.set(job.job_id,job);
    job.completion=Promise.resolve().then(async()=>{job.abort.signal.throwIfAborted();job.status='running';const tab=await client.tab();await client.begin(tab);try{await run(job);job.abort.signal.throwIfAborted();job.status='done';job.stage=args.dry_run?'dry run complete':'done';}finally{await client.end(tab);}}).catch(e=>{if(job.status!=='cancelled'){job.status='failed';job.stage='failed';job.error=e.message;}});
    return awaitJobs([job],args.wait_seconds??(args.wait_for_completion?45:0));
  }
  async function settle(child,parent) {
    parent.child_job_ids.push(child.job_id);
    const abort=()=>{child.abort.abort();child.status='cancelled';child.stage='cancelled';};
    parent.abort.signal.addEventListener('abort',abort,{once:true});
    try{parent.abort.signal.throwIfAborted();await child.completion;parent.abort.signal.throwIfAborted();parent.credits_used+=(child.credits_used||0);if(child.status!=='done')throw new Error(child.error||'Generation was cancelled');parent.project_id=child.project_id;return child;}finally{parent.abort.signal.removeEventListener('abort',abort);}
  }
  async function downloadFiles(files,args,index) {
    if(!args.download_folder&&!args.filename&&!args.tag_filenames)return files;
    const folder=String(args.download_folder||'flow-media').replace(/^~\//,'').replace(/^\/+|\/+$/g,'');
    if(folder.split('/').includes('..'))throw new Error('Download folder cannot contain ..');
    // v1.2.4: copy all files of a scene in parallel (order kept by index).
    return Promise.all(files.map(async(file,n)=>{
      const ext=file.type==='video'?'mp4':'jpg';
      const name=args.filename&&files.length===1?args.filename:`${String(index+1).padStart(3,'0')}_${args.tag_filenames?safeName(args.prompt?.match(/#([\w-]+)/)?.[1]||'scene'):file.media_id}${files.length>1?'_'+(n+1):''}.${ext}`;
      const saved=await chrome.antigem.copyFile({from:file.path,to:`~/${folder}/${safeName(name)}`});return {...file,path:saved.path};
    }));
  }
  const imageModel=value=>{
    const raw=String(value||'Nano Banana 2.1').replace(/^🍌\s*/,'').trim();
    const low=raw.toLowerCase();
    if(['nano-banana-3','nano banana 3','nano-banana-3.0','nano banana 3.0','nanobanana3','banana-3','nb3','beluga_thinking_med','beluga_thinking_low','beluga_thinking_high'].includes(low))return 'Nano Banana 3';
    if(['imagen-3','narwhal','imagen 3','nano-banana-2.1','nano banana 2.1','nano-banana-2','nano banana','beluga'].includes(low))return 'Nano Banana 2.1';
    if(['nano-banana-pro','nano banana pro','banana-pro','nb-pro','gem_pix_2'].includes(low))return 'Nano Banana Pro';
    if(['nano-banana-2-lite','nano banana 2 lite','nano banana lite','harbor_seal'].includes(low))return 'Nano Banana 2 Lite';
    if(!IMAGE_MODELS.includes(raw))throw new Error('Unsupported image model: '+raw);return raw;
  };
  const videoModel=value=>({ 'omni-flash-1.2':'Omni Flash 1.2','omni-1.2-flash':'Omni Flash 1.2','omni-flash':'Omni Flash 1.2','omni flash 1.2':'Omni Flash 1.2','omni 1.2 flash':'Omni Flash 1.2','veo-omni':'Omni 1.1 Flash','omni-flash-1.1':'Omni 1.1 Flash','omni-1.1-flash':'Omni 1.1 Flash','veo-quality':'Veo 3.1 - Quality','veo-lite':'Veo 3.1 - Lite','veo-fast':'Veo 3.1 - Fast' }[value]||value||'Omni Flash 1.2');
  function generation(args,video) {
    const model=video?videoModel(args.model):imageModel(args.model);
    const duration=args.duration??(model==='Omni Flash 1.2'?10:8);
    if(args.seed!=null)throw new Error('seed cannot be selected by the current Flow website UI');
    const references=args.no_references?[]:[...new Set([...(args.hero_references||[]),...(args.references||[]),...(args.reference_media_ids||[]),...(args.reference_assets||[]),...(args.character_names||[])].filter(Boolean))];
    return {...args,prompt:args.prompt||args.action_prompt,model,duration,count:args.count??args.output_count??1,aspect_ratio:args.aspect_ratio||(video?'9:16':'3:4'),references,start_frame:args.start_frame||args.start_image_id,end_frame:args.end_frame||args.end_image_id};
  }
  async function childGeneration(args,video,parent,budget) {
    if(budget&&(!Number.isFinite(budget.limit)||budget.limit<0))throw new Error('max_credits must be non-negative');
    const request=generation(args,video);
    const tried=new Set();
    let activeModel=request.model;
    while(true){
      tried.add(activeModel);
      const child=enqueue(normalize({...request,model:activeModel,budget},video));
      try{return await settle(child,parent);}
      catch(error){
        error.flow_job_id=child.job_id;
        const canCascade=!video&&args.auto_fallback_model!==false&&WORKFLOW_QUOTA_RE.test(error?.message||'');
        const nextModel=canCascade?(activeModel==='Nano Banana 3'&&!tried.has('Nano Banana 2.1')?'Nano Banana 2.1':IMAGE_QUOTA_CHAIN.find(m=>!tried.has(m))):null;
        if(!nextModel)throw error;
        parent.stage=`${activeModel} fallback -> switching to ${nextModel}`;
        activeModel=nextModel;
      }
    }
  }
  async function registerCharacter(name,id,projectId,extra={}) {
    const handle=handleOf(name);if(!handle)throw new Error('character_name is required');
    if(id)await execute('flow_rename_project_media',{media_id:id,title:handle});
    client.libraryCache.delete(projectId);
    return remember({handle,name:handle,media_id:id,project_id:projectId,mentionSyntax:'@'+handle,...extra});
  }
  async function characters(args={}) {
    const tabId=await client.tab();const project=args.project_id||(await client.js(tabId,'s.ui()')).projectId;
    const stored=Object.values(await registry()).filter(c=>!project||c.project_id===project);
    const readDom=()=>client.evaluate(tabId,()=>{
      const BAD_ICON_RE=/^(?:account_circle|accessibility_new|person_add|person_outline|person|face|add|add_2|close|edit|delete|more_vert|auto_awesome|spark|spark_off|check|done|save|cancel|me|my avatar|create my avatar|create avatar|add character|add avatar|ingredient(?:s)?|ingredient image|image ingredient|reference image|add ingredient(?:s)?|character thumbnail|avatar thumbnail|asset thumbnail|untitled|characters?|avatars?|new character|create character|upload|upload media|no assets(?: found)?\.?)$/i;
      const clean=(el)=>{let t=String(el.innerText||el.textContent||'').replace(/\s+/g,' ').trim();el.querySelectorAll('mat-icon,.material-symbols-outlined,.material-symbols-rounded,.google-symbols,i').forEach(ic=>{const s=String(ic.textContent||'').trim();if(s)t=t.replace(s,' ');});return t.replace(/\s+/g,' ').trim();};
      return Array.from(document.querySelectorAll('flow-character-tile,[data-character-name],.character-tile,flow-add-menu-popover-content button.asset-item')).map(el=>{
        const img=el.querySelector('img'),src=img?.currentSrc||img?.src||'';
        const mid=el.getAttribute('data-media-id')||el.getAttribute('media-id')||/\/(?:image|media)\/([^?/#]+)/.exec(src)?.[1]||null;
        const raw=(el.getAttribute('data-character-name')||el.getAttribute('aria-label')||clean(el)||'').split('\n')[0];
        const name=raw.replace(/^(?:account_circle|person|face|add|close|edit|delete|more_vert)\s+/i,'').trim();
        return {name,media_id:mid,type:'native_character'};
      }).filter(c=>c.name&&c.name.length<=80&&!BAD_ICON_RE.test(c.name));
    });
    let native=await readDom().catch(()=>[]);
    if(args.scan_menu!==false && native.length===0){
      try{
        await client.js(tabId,'s.openAddMenu()').catch(()=>null);
        await sleep(180);
        const found=[];
        for(const tabName of ['Characters','Avatars']){
          const sw=await client.js(tabId,`s.switchAddMenuTab(${JSON.stringify(tabName)})`).catch(()=>null);
          if(sw?.ok){
            await sleep(180);
            const list=await readDom().catch(()=>[]);
            for(const item of list)if(!found.some(x=>handleOf(x.name)===handleOf(item.name)))found.push(item);
          }
        }
        if(found.length)native=found;
      }finally{
        await client.js(tabId,'(s.closeAddMenu(), s.escape())').catch(()=>null);
      }
    }
    return [...stored,...native.filter(n=>!stored.some(s=>s.handle===handleOf(n.name)))];
  }
  async function openCharacterStudio(args={}) {
    return client.exclusive(async()=>{
      const tabId=await client.tab();await client.begin(tabId);
      try{
        const project=await client.project(tabId,args.project_id);
        let entryMethod='already_open';
        const isInStudio=()=>client.evaluate(tabId,()=>/\/character(\/|$|\?|#)/i.test(location.href||'')||!!document.querySelector('flow-character-page,flow-character-prompt-box'));
        if(!(await isInStudio())){
          const triedMenu=await client.evaluate(tabId,()=>{
            const btn=document.querySelector('button[aria-label="Add media menu"]');
            if(!btn||btn.offsetWidth===0)return false;
            btn.click();return true;
          }).catch(()=>false);
          if(triedMenu){
            const clickedItem=await client.wait(()=>client.evaluate(tabId,()=>{
              const item=Array.from(document.querySelectorAll('.cdk-overlay-pane [role="menuitem"],.cdk-overlay-pane flow-menu-item,.cdk-overlay-pane button')).find(el=>el.offsetWidth>0&&/create character/i.test(el.innerText||el.getAttribute('aria-label')||''));
              if(!item)return false;
              (item.querySelector('button')||item).click();return true;
            }),1800,40).catch(()=>false);
            if(clickedItem){
              entryMethod='add_media_menu';
              await client.wait(isInStudio,4000,60).catch(()=>{});
            }else{
              await client.js(tabId,'s.escape()').catch(()=>{});
            }
          }
          if(!(await isInStudio())){
            const triedFilter=await client.evaluate(tabId,()=>{
              const f=document.querySelector('flow-media-filter-bar button[aria-label="Characters"]');
              if(!f||f.offsetWidth===0)return false;
              f.click();return true;
            }).catch(()=>false);
            if(triedFilter){
              const clickedNew=await client.wait(()=>client.evaluate(tabId,()=>{
                const nb=Array.from(document.querySelectorAll('button,[role="button"]')).find(b=>b.offsetWidth>0&&/^(?:\+\s*)?(?:new|create)\s+character$/i.test((b.innerText||b.getAttribute('aria-label')||'').replace(/\b(?:add|add_2|person_add)\b/gi,'').trim()));
                if(!nb)return false;
                nb.click();return true;
              }),2000,50).catch(()=>false);
              if(clickedNew){
                entryMethod='characters_filter_new';
                await client.wait(isInStudio,4000,60).catch(()=>{});
              }
            }
          }
          if(!(await isInStudio())){
            entryMethod='direct_route';
            await client.page(tabId,project,'/character');
          }
        }
        const info=await client.evaluate(tabId,()=>{
          const modelBtn=document.querySelector('flow-character-prompt-box button[aria-label="Select model family"],button[aria-label="Select model family"]');
          const box=document.querySelector('flow-character-prompt-box div.ProseMirror[role="textbox"],flow-character-prompt-box [contenteditable="true"],textarea[placeholder*="character" i]');
          const formatChip=Array.from(document.querySelectorAll('flow-character-prompt-box button,button')).find(b=>b.offsetWidth>0&&/format prompt/i.test(b.innerText||b.getAttribute('aria-label')||''));
          return {url:location.href,in_character_studio:!!box||/\/character(\/|$)/i.test(location.pathname||''),prompt_ready:!!box,active_model:modelBtn?modelBtn.innerText.replace(/arrow_drop_down/g,'').trim():null,has_format_prompt:!!formatChip};
        });
        return {success:true,project_id:project,entry_method:entryMethod,...info};
      }finally{await client.end(tabId);}
    });
  }
  async function studio(args,parent) {
    return client.exclusive(async()=>{
      const tabId=await client.tab();await client.begin(tabId);
      let project;
      try{
        if(args.max_credits!=null&&!args.dry_run)throw new Error('Native Character Studio cannot enforce max_credits; use native_studio=false');
        project=await client.project(tabId,args.project_id);parent.project_id=project;
        parent.stage='opening Character Studio';
        const openedViaMenu=await client.evaluate(tabId,()=>{
          if(/\/character(\/|$)/i.test(location.pathname||'')&&document.querySelector('flow-character-prompt-box'))return 'already';
          const btn=document.querySelector('button[aria-label="Add media menu"]');
          if(btn&&btn.offsetWidth>0){btn.click();return 'menu';}
          return 'none';
        }).catch(()=>'none');
        if(openedViaMenu==='menu'){
          const ok=await client.wait(()=>client.evaluate(tabId,()=>{
            const item=Array.from(document.querySelectorAll('.cdk-overlay-pane [role="menuitem"],.cdk-overlay-pane flow-menu-item,.cdk-overlay-pane button')).find(el=>el.offsetWidth>0&&/create character/i.test(el.innerText||el.getAttribute('aria-label')||''));
            if(!item)return false;
            (item.querySelector('button')||item).click();return true;
          }),1800,40).catch(()=>false);
          if(ok)await client.wait(()=>client.evaluate(tabId,()=>!!document.querySelector('flow-character-prompt-box [contenteditable="true"],flow-character-prompt-box div.ProseMirror,textarea[placeholder*="character" i]')),4500,60).catch(()=>{});
          else await client.js(tabId,'s.escape()').catch(()=>{});
        }
        const ready=await client.evaluate(tabId,()=>!!document.querySelector('flow-character-prompt-box [contenteditable="true"],flow-character-prompt-box div.ProseMirror,textarea[placeholder*="character" i]')).catch(()=>false);
        if(!ready)await client.page(tabId,project,'/character');
        if(args.model){
          const wantModel=imageModel(args.model);
          await client.evaluate(tabId,async want=>{
            const btn=document.querySelector('flow-character-prompt-box button[aria-label="Select model family"],button[aria-label="Select model family"]');
            if(!btn||btn.offsetWidth===0)return false;
            if((btn.innerText||'').toLowerCase().includes(want.toLowerCase()))return true;
            btn.click();
            await new Promise(r=>setTimeout(r,220));
            const items=Array.from(document.querySelectorAll('.cdk-overlay-pane [role="menuitem"],.cdk-overlay-pane flow-menu-item,.cdk-overlay-pane button'));
            const hit=items.find(el=>el.offsetWidth>0&&(el.innerText||'').toLowerCase().includes(want.toLowerCase()));
            if(hit){(hit.querySelector('button')||hit).click();return true;}
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
            return false;
          },[wantModel]).catch(()=>{});
          await sleep(150);
        }
        const before=await client.evaluate(tabId,()=>[...document.querySelectorAll('img')].map(i=>i.currentSrc||i.src));
        await client.evaluate(tabId,promptText=>{
          const normWs=s=>String(s||'').replace(/\s+/g,' ').trim();
          const box=document.querySelector("flow-character-prompt-box div.ProseMirror[role='textbox'],flow-character-prompt-box [contenteditable='true'],textarea[placeholder*='character' i],input[placeholder*='character' i],div.ProseMirror,[contenteditable='true']");
          if(!box)throw new Error('Character Studio prompt box not found');
          box.focus();if('value'in box){const setter=Object.getOwnPropertyDescriptor(box.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype,'value').set;setter.call(box,promptText);box.dispatchEvent(new Event('input',{bubbles:true}));}else{document.execCommand('selectAll');document.execCommand('insertText',false,promptText);}
          if(normWs(box.value||box.innerText||'')!==normWs(promptText))throw new Error('Character Studio did not accept the prompt');
          return true;
        },[args.prompt]);
        if(args.format_prompt){
          await client.evaluate(tabId,()=>{
            const chip=Array.from(document.querySelectorAll('flow-character-prompt-box button,button')).find(b=>b.offsetWidth>0&&!b.disabled&&/format prompt/i.test(b.innerText||b.getAttribute('aria-label')||''));
            if(chip)chip.click();
          }).catch(()=>{});
          await sleep(1200);
        }
        const prepared=await client.wait(async()=>client.evaluate(tabId,()=>{
          const scope=document.querySelector('flow-character-prompt-box')||document;
          const buttons=[...scope.querySelectorAll('button')];const button=buttons.find(b=>b.matches('button.generate-icon-button,flow-generate-icon-button button')||/generate|start generation/i.test(b.getAttribute('aria-label')||''))||buttons.find(b=>b.querySelector('mat-icon')?.textContent.trim()==='arrow_forward');
          if(!button||button.disabled||button.classList.contains('mat-mdc-button-disabled'))return false;const r=button.getBoundingClientRect(),v=visualViewport,hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
          if(!(r.width>0&&r.height>0&&(hit===button||button.contains(hit))))return false;
          const cx=r.left+r.width/2-(v?.offsetLeft||0),cy=r.top+r.height/2-(v?.offsetTop||0);
          return {x:Math.round(cx),y:Math.round(cy),fx:cx/(v?.width||innerWidth),fy:cy/(v?.height||innerHeight)};
        }),5000,30).catch(()=>{throw new Error('Character Studio Send is not ready');});
        if(args.dry_run){parent.stage='dry run: Character Studio prepared without sending';parent.request_sent={validated_ui:true,character_name:args.character_name,model:args.model?imageModel(args.model):'Nano Banana 2.1',sent:false};return;}
        parent.abort.signal.throwIfAborted();
        await client.tapOrClick(tabId,prepared,null,null,{expectSubmit:false}).catch(()=>{});
        await sleep(500);
        await client.evaluate(tabId,()=>{
          const scope=document.querySelector('flow-character-prompt-box')||document;
          const button=scope.querySelector('button.generate-icon-button,flow-generate-icon-button button,button[aria-label="Start generation"]');
          if(button&&!button.disabled&&!button.classList.contains('mat-mdc-button-disabled'))button.click();
        }).catch(()=>{});
        parent.stage='waiting for character candidates';
        await client.wait(async()=>client.evaluate(tabId,()=>!!document.querySelector('flow-character-candidate,.character-candidate-card,.candidate-item,button[aria-label="Edit name"],input.name-input,input.editable-text-input,input[aria-label="Character name"]')),180000,500,parent.abort.signal);
        await client.evaluate(tabId,()=>{const candidate=document.querySelector('flow-character-candidate,.character-candidate-card,.candidate-item');if(candidate)candidate.click();const edit=document.querySelector("button[aria-label='Edit name'],button[aria-label*='edit name' i]");if(edit)edit.click();});
        const result=await client.wait(async()=>client.evaluate(tabId,(name,before)=>{
          let input=document.querySelector('input.name-input,input.editable-text-input,input[aria-label="Character name"],input[placeholder*="name" i]');
          if(!input){const edit=document.querySelector("button[aria-label='Edit name'],button[aria-label*='edit name' i]");if(edit)edit.click();input=document.querySelector('input.name-input,input.editable-text-input,input[aria-label="Character name"]');}
          if(input&&input.value!==name){Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,name);input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));}
          const images=[...document.querySelectorAll('flow-character-candidate img,.character-candidate-card img,.character-preview img,img')];const image=images.find(i=>!before.includes(i.currentSrc||i.src)&&/\/(?:image|media)\//.test(i.currentSrc||i.src));
          const hostMid=image?.closest('[data-media-id],[media-id]')?.getAttribute('data-media-id');
          const mediaId=hostMid||/\/(?:image|media)\/([^?/#]+)/.exec(image?.currentSrc||image?.src||'')?.[1]||null;
          const done=[...document.querySelectorAll('button')].find(b=>b.offsetWidth>0&&/^(done|save)$/i.test(b.innerText.trim())&&!b.disabled);
          if(done&&(!input||input.value===name)){done.click();return {saved:true,mediaId};}
          return false;
        },[args.character_name,before]),12000,80,parent.abort.signal).catch(()=>{throw new Error('Character Studio did not offer a ready Save/Done action');});
        if(!result.saved)throw new Error('Character was not saved');
        parent.stage='verifying saved character';
        await client.wait(async()=>client.evaluate(tabId,name=>{
          if(!/\/character\b/i.test(location.pathname))return true;
          return [...document.querySelectorAll('flow-character-tile,[data-character-name],.character-tile')].some(tile=>(tile.getAttribute('data-character-name')||tile.innerText||'').trim().toLowerCase().includes(name.toLowerCase()));
        },[args.character_name]),15000,250,parent.abort.signal).catch(()=>{});
        parent.studio_settings='Current Character Studio configuration';parent.character=await remember({handle:handleOf(args.character_name),name:args.character_name,media_id:result.mediaId,project_id:project,type:'native_character',auto_selected:true,mentionSyntax:'@'+handleOf(args.character_name)});
        if(result.mediaId){
          parent.media_ids=[result.mediaId];
          parent.files=[await client.file(tabId,result.mediaId)];
          await recordFlowProvenance(chrome, args.download_folder || 'flow-media', parent.files, { jobId: parent.job_id, mode: 'character_studio', model: args.model ? imageModel(args.model) : 'Nano Banana 2.1' });
        }
      }finally{if(project)await client.page(tabId,project).catch(()=>{});await client.end(tabId);}
      if(args.auto_attach){await call('flow_attach_prompt_references',{project_id:project,references:[parent.character?.media_id||parent.character?.name||args.character_name]}).catch(()=>{});if(parent.character)parent.character.attached=true;}
    });
  }
  async function analyze(args) {
    const files=[];for(const dir of args.asset_dirs||['~/assets']){try{files.push(...await chrome.antigem.listFiles({path:dir,recursive:true,limit:1000}));}catch(error){if(args.asset_dirs)throw error;}}
    setLocalAssetIndex(files);
    return analyzeAndBreakdownScript({...args,raw_input:args.raw_input||args.script_text});
  }
  async function batch(args) {
    let prompts=args.prompts||args.items||[];
    let analysis;
    const raw=args.script_text||args.raw_input;
    if(!prompts.length&&raw){if(args.auto_breakdown){analysis=await analyze(args);prompts=analysis.storyboard.map(s=>({prompt:s.prompt,references:s.references||[]}));}else prompts=String(raw).split(/\n\s*\n/).map(s=>s.trim()).filter(Boolean);}
    if(!prompts.length)throw new Error('prompts, items or script_text is required');if(prompts.length>500)throw new Error('At most 500 scenes per workflow');
    if(args.mode&&!['textToVideo','textToImage'].includes(args.mode))throw new Error('mode must be textToVideo or textToImage');
    const video=args.mode!=='textToImage';
    if(args.is_concat&&!video)throw new Error('is_concat requires video mode');
    const concurrency=Math.max(1,Math.min(8,args.concurrent_prompts??2));
    const pacing=args.pacing_delay_sec??0;if(!Number.isFinite(pacing)||pacing<0||pacing>60)throw new Error('pacing_delay_sec must be 0–60');
    const budget=args._budget||(args.max_credits==null?null:{limit:args.max_credits,used:0});if(budget&&(!Number.isFinite(budget.limit)||budget.limit<0))throw new Error('max_credits must be non-negative');
    return workflow(args.is_concat?'scene_chain':'batch',args,async parent=>{
      parent.total=prompts.length;parent.completed=0;parent.analysis=analysis;parent.scenes=prompts.map((p,index)=>({index,prompt:typeof p==='string'?p:p.prompt,status:'queued'}));
      let previous=args.previous_media_id||null;
      const runScene=async(index)=>{
        parent.abort.signal.throwIfAborted();const item=typeof prompts[index]==='string'?{prompt:prompts[index]}:prompts[index];
        let parameters={...args,...item};if(item.references?.length===0&&!args.no_references)parameters.references=args.hero_references||args.references||[];parent.scenes[index].status='running';
        if(args.is_concat&&previous){const frame=await execute('flow_extract_video_frame',{media_id:previous,upload:true,project_id:args.project_id});const userRefs=parameters.no_references?[]:(parameters.references?.length?parameters.references:(parameters.hero_references||[]));const canStackRefs=userRefs.length>0&&!String(videoModel(parameters.model)).includes('Quality');if(canStackRefs){const mergedRefs=[frame.media_id,...userRefs.filter(r=>r&&r!==frame.media_id)];parameters={...parameters,references:mergedRefs,hero_references:userRefs,start_frame:undefined};}else{parameters={...parameters,references:[],hero_references:[],start_frame:frame.media_id};}}
        let child,error;
        const safetyRe=/safety|policy|violat|prohibited|sensitive|inappropriate|guideline|harmful|nsfw|content moderation|prompt.*(?:flag|reject)/i;
        const explicitRetries=args.max_retries==null?0:Math.min(3,Math.max(0,args.max_retries));
        const maxAttempts=explicitRetries+(args.max_retries===0?0:1);
        let healed=false;
        for(let attempt=0;attempt<=maxAttempts;attempt++){
          try{parent.stage=`scene ${index+1}/${prompts.length}${attempt?' retry '+attempt:''}`;child=await childGeneration(parameters,video,parent,budget);break;}
          catch(e){error=e;const last=jobs.get(e.flow_job_id);const isSafety=!healed&&safetyRe.test(e.message);if(parent.abort.signal.aborted||attempt===maxAttempts||(last?.send_attempted&&!/Request blocked before sending/.test(last?.error||'')&&!isSafety)||last?.credits_used>0||last?.media_ids?.length)throw e;if(isSafety){healed=true;parameters={...parameters,prompt:remodifyPromptForSafety(parameters.prompt)};await sleep(150);continue;}if(attempt>=explicitRetries||!/not ready|attachment|settings|prompt|picker|before sending|No tab|Cannot access/i.test(e.message))throw e;await sleep(200*(attempt+1));}
        }
        if(!child)throw error;
        parent.project_id=child.project_id;const files=await downloadFiles(child.files,{...args,prompt:item.prompt},index);parent.files.push(...files);parent.media_ids.push(...(child.media_ids||[]));parent.completed++;parent.scenes[index]={...parent.scenes[index],status:'done',files,media_ids:child.media_ids||[],job_id:child.job_id,fast_path:child.fast_path};
        if(args.is_concat){previous=child.media_ids?.[0];if(args.dry_run&&index+1<prompts.length&&!previous){parent.chain_preview={requires_completed_previous_video:true,remaining_scenes:prompts.length-index-1};return false;}}
        return true;
      };
      const run=async index=>{try{return await runScene(index);}catch(error){parent.scenes[index]={...parent.scenes[index],status:parent.abort.signal.aborted?'cancelled':'failed',error:error.message};throw error;}};
      if(args.is_concat){for(let i=0;i<prompts.length;i++){if(await run(i)===false)break;if(pacing)await sleep(pacing*1000);}}
      else if(args.rapid_dispatch!==false){const pending=[];for(let i=0;i<prompts.length;i++){parent.abort.signal.throwIfAborted();pending.push(run(i).then(value=>({value}),error=>({error})));if(pacing)await sleep(pacing*1000);}const results=await Promise.all(pending);const failures=results.filter(r=>r.error);if(failures.length)throw new Error(failures.map(r=>r.error.message).join('; '));}
      else {let next=0;const results=await Promise.allSettled(Array.from({length:Math.min(concurrency,prompts.length)},async()=>{while(next<prompts.length){const index=next++;await run(index);if(pacing)await sleep(pacing*1000);}}));const errors=results.filter(r=>r.status==='rejected');if(errors.length)throw new Error(errors.map(r=>r.reason.message).join('; '));}
    });
  }
  async function call(tool,args={}) {
    if(tool==='flow_check_video_render_status'){const ids=[...(args.media_ids||[]),...(args.media_id?[args.media_id]:[])];if(!ids.length)throw new Error('media_ids or media_id required');return execute('flow_check_video_render_status',{media_ids:ids,download:args.download!==false});}
    if(tool==='flow_upload_local_media'){
      if(args.file_paths?.length)return execute('flow_upload_local_media',args);
      const uploaded=await execute('flow_upload_local_media',{file_paths:[args.file_path],project_id:args.project_id});const title=args.asset_name||args.file_name;if(title){await execute('flow_rename_project_media',{media_id:uploaded[0].media_id,title});client.libraryCache.clear();uploaded[0].title=title;uploaded[0].asset_name=title;}if(args.auto_attach){await call('flow_attach_prompt_references',{project_id:args.project_id,references:[uploaded[0].media_id]});uploaded[0].attached=true;}return uploaded;
    }
    if(tool==='flow_rename_project'){const tab=await client.tab();const pid=args.project_id||(await client.js(tab,'s.ui()')).projectId;const title=args.title||args.new_name;if(!title)throw new Error('title or new_name required');return execute('flow_rename_project',{project_id:pid,title});}
    if(tool==='flow_open_character_studio')return openCharacterStudio(args);
    if(tool==='flow_get_model_and_prompt_guide')return {image_models:IMAGE_MODELS,video_models:VIDEO_MODELS,image_quota_fallback_chain:IMAGE_QUOTA_CHAIN,image_aspects:ALL_IMAGE_ASPECTS,image_resolutions:['1k','2k'],thinking_levels:['Low','Medium','High'],image_upscale_resolutions:['2K','4K','8K'],video_aspects:['16:9','9:16'],video_upscale_resolutions:['1080p','4K'],omni:{durations:[3,4,5,6,7,8,9,10,11,12,13,14,15],resolutions:['360p','720p','1080p'],can_extend:true,default_model:'Omni Flash 1.2'},omni_1_1:{durations:[4,5,6,8,10],resolutions:['360p','720p'],retiring_on:'2026-12-05'},veo:{durations:[4,6,8],duration:8,resolution:'720p',resolutions:['720p','1080p'],can_extend:false,extend_retired:'2026-11-05'},count:[1,2,3,4],add_ingredients_tabs:['All','Style','Images','Videos','Voices','Characters','Avatars','Uploads'],character_studio_entry:['Add media menu (+) -> Create character','Characters filter -> New character','Direct route /project/<id>/character'],references:'Media IDs, local paths or registered @handles; ingredients and start/end frames are separate modes',batch_limit:500,caching:'Settings fingerprint and 30-second tab readiness cache; warm text-only requests fill and send directly',character_modes:['native_studio','named_reference_asset'],dry_run:'Build and validate generation requests without sending to Google'};
    if(tool==='flow_break_script_into_storyboard')return analyze(args);
    if(tool==='flow_batch_generate_standard'){const rapid=Boolean(args.rapid_dispatch);const image=args.mode==='textToImage'||/banana|imagen/i.test(args.model||'');return batch({...args,...(rapid?{auto_breakdown:args.auto_breakdown!==false,mode:image?'textToImage':'textToVideo',rapid_dispatch:true}:{})});}
    if(tool==='flow_run_storyboard_pipeline')return workflow('storyboard',args,async parent=>{
      const analysis=args.auto_breakdown===false?null:await analyze(args);parent.analysis=analysis;
      const scenes=args.prompts||args.items||(analysis?analysis.storyboard.map(s=>({prompt:s.prompt,references:s.references||[]})):String(args.script_text||args.raw_input||'').split(/\n\s*\n/).filter(Boolean));
      if(!scenes.length)throw new Error('Storyboard has no scenes');
      let hero=args.no_references?[]:(args.hero_references||analysis?.heroReferences||[]);
      const budget=args.max_credits==null?null:{limit:args.max_credits,used:0};
      const available=await registry();const entities=analysis?.entities||[];parent.characters=[];
      if(!args.no_references)for(const name of hero){parent.abort.signal.throwIfAborted();if(Object.values(available).some(c=>c.handle===handleOf(name)&&c.media_id))continue;
        const entity=entities.find(e=>e.handle===handleOf(name));if(!entity)continue;
        parent.stage='preparing character '+entity.handle;
        if(entity.localAssetPath){const entry=await call('flow_upload_character_reference',{file_path:entity.localAssetPath,character_name:entity.handle,project_id:args.project_id});parent.characters.push(entry);}
        else{const child=await childGeneration({...args,prompt:entity.referencePrompt,model:args.image_model||'Nano Banana 2.1',references:[],count:1},false,parent,budget);parent.files.push(...child.files);if(!args.dry_run)parent.characters.push(await registerCharacter(entity.handle,child.media_ids[0],child.project_id,{type:entity.type||'reference_asset'}));}
      }
      if(args.dry_run&&parent.child_job_ids.length){parent.next_stage={scenes:scenes.length,hero_references:hero,requires_generated_reference_ids:true};return;}
      const result=await batch({...args,prompts:scenes,hero_references:hero,references:hero,is_concat:args.is_concat??true,auto_breakdown:false,_budget:budget,wait_seconds:0});const child=jobs.get(result.job_id);await settle(child,parent);parent.files.push(...child.files);parent.media_ids.push(...child.media_ids);parent.scenes=child.scenes;
    });
    if(tool==='flow_chain_next_video_scene'){
      let previous=args.previous_media_id||args.media_id;
      if(!previous){const recent=await execute('flow_get_latest_project_media',{type:'video',count:1});previous=recent[0]?.media_id||recent[0]?.mediaId;}
      if(!previous)throw new Error('No previous video found; provide previous_media_id');
      return batch({...args,prompts:[args.prompt||args.next_prompt],previous_media_id:previous,is_concat:true});
    }
    if(tool==='flow_list_saved_characters')return characters(args);
    if(tool==='flow_generate_character_reference'){
      if(!args.character_name||!args.prompt)throw new Error('character_name and prompt are required');
      return workflow('generate_character',args,async parent=>{
        if(args.native_studio!==false){await studio(args,parent);return;}
        const child=await childGeneration({...args,model:imageModel(args.model)},false,parent,args.max_credits==null?null:{limit:args.max_credits,used:0});parent.files=child.files;parent.media_ids=child.media_ids||[];
        if(!args.dry_run)parent.character=await registerCharacter(args.character_name,parent.media_ids[0],child.project_id,{prompt:args.prompt,type:'reference_asset'});
        else parent.request_sent=child.request_sent;
      });
    }
    if(tool==='flow_upload_character_reference'){
      if(!args.file_path||!args.character_name)throw new Error('file_path and character_name are required');
      const uploaded=await execute('flow_upload_local_media',{file_paths:[args.file_path],project_id:args.project_id});const tab=await client.tab();const entry=await registerCharacter(args.character_name,uploaded[0].media_id,(await client.js(tab,'s.ui()')).projectId,{type:'reference_asset'});if(args.auto_attach){await call('flow_attach_prompt_references',{project_id:args.project_id,references:[uploaded[0].media_id]});entry.attached=true;}return entry;
    }
    if(tool==='flow_rename_character_reference'){
      const old=handleOf(args.old_name),name=handleOf(args.new_name);if(!old||!name)throw new Error('old_name and new_name are required');
      const data=await registry(),tab=await client.tab(),project=args.project_id||(await client.js(tab,'s.ui()')).projectId;const entry=data[project+':'+old];
      if(entry&&entry.type!=='native_character'){if(entry.media_id)await execute('flow_rename_project_media',{media_id:entry.media_id,title:name});delete data[project+':'+old];return remember({...entry,handle:name,name,mentionSyntax:'@'+name});}
      return client.exclusive(async()=>{await client.begin(tab);try{
        const switchedToChars=await client.evaluate(tab,oldName=>{
          const hasTile=()=>[...document.querySelectorAll('flow-character-tile,[data-character-name],.character-tile')].some(t=>(t.getAttribute('data-character-name')||t.innerText.split('\n')[0]).trim().toLowerCase()===oldName.toLowerCase());
          if(hasTile())return false;
          const filterBtn=document.querySelector('flow-media-filter-bar button[aria-label="Characters"]');
          if(filterBtn&&filterBtn.offsetWidth>0){filterBtn.click();return true;}
          return false;
        },[args.old_name]).catch(()=>false);
        if(switchedToChars)await sleep(350);
        await client.evaluate(tab,oldName=>{
          const tile=[...document.querySelectorAll('flow-character-tile,[data-character-name],.character-tile')].find(t=>(t.getAttribute('data-character-name')||t.innerText.split('\n')[0]).trim().toLowerCase()===oldName.toLowerCase());
          if(!tile)throw new Error('Native character was not found in the current view');const more=tile.querySelector("button[aria-label*='more' i],button.more-button");if(more)more.click();else tile.click();
        },[args.old_name]);
        const result=await client.wait(async()=>client.evaluate(tab,(oldName,newName)=>{
          const rename=[...document.querySelectorAll('[role=menuitem],button')].find(b=>/^rename$/i.test(b.innerText.trim()));if(rename)rename.click();
          const input=document.querySelector("input.character-name-input,input[aria-label*='Character name' i],[role=dialog] input");
          if(input){Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,newName);input.dispatchEvent(new Event('input',{bubbles:true}));const save=[...document.querySelectorAll('[role=dialog] button')].find(b=>/save|done|confirm/i.test(b.innerText)&&!b.disabled);if(save){save.click();return {old_name:oldName,new_name:newName};}}
          return false;
        },[args.old_name,name]),5000,50).catch(()=>{throw new Error('Character rename dialog did not become ready');});
        if(entry){delete data[project+':'+old];await remember({...entry,handle:name,name,mentionSyntax:'@'+name});}return result;}finally{await client.end(tab);}});
    }
    if(tool==='flow_run_character_asset_pipeline'){
      return workflow('character_pipeline',args,async parent=>{
        const analysis=args.characters?.length?null:await analyze(args);const entities=args.characters?.length?args.characters:(analysis.entities||[]).map(e=>({name:e.handle,prompt:e.referencePrompt,local_path:e.localAssetPath}));if(!entities.length)throw new Error('No entities found; provide characters explicitly');
        parent.characters=[];const budget=args.max_credits==null?null:{limit:args.max_credits,used:0};
        for(let i=0;i<entities.length;i++){parent.abort.signal.throwIfAborted();const entity=entities[i];parent.stage=`character ${i+1}/${entities.length}`;
          let character;if(entity.local_path)character=await call('flow_upload_character_reference',{file_path:entity.local_path,character_name:entity.name,project_id:args.project_id});
          else{const child=await childGeneration({...args,prompt:entity.prompt,model:args.image_model||'Nano Banana 2.1',count:1,references:[]},false,parent,budget);parent.files.push(...child.files);parent.media_ids.push(...(child.media_ids||[]));if(!args.dry_run)character=await registerCharacter(entity.name,child.media_ids[0],child.project_id,{prompt:entity.prompt,type:entity.type||'reference_asset'});}
          if(character)parent.characters.push(character);
        }
        if(args.video_scenes?.length){if(args.dry_run){parent.next_stage={video_scenes:args.video_scenes.length,requires_generated_reference_ids:true};return;}const scenes=args.video_scenes.map(s=>({prompt:s.action_prompt,references:['@'+handleOf(s.character_name)]}));const result=await batch({...args,model:args.video_model||'Omni Flash 1.2',items:scenes,prompts:scenes,is_concat:args.is_concat!==false,_budget:budget,wait_seconds:0});const child=jobs.get(result.job_id);await settle(child,parent);parent.files.push(...child.files);parent.media_ids.push(...child.media_ids);parent.scenes=child.scenes;}
      });
    }
    if(tool==='flow_attach_prompt_references')return client.exclusive(async()=>{
      const tab=await client.tab();await client.begin(tab);try{const project=await client.project(tab,args.project_id);if(args.clear_stale)await client.clear(tab);const values=args.references||args.asset_names||[args.asset_name].filter(Boolean);if(!values.length)throw new Error('references or asset_name is required');const library=await client.contents(tab,project,true);for(const value of values){const resolvedId=await client.resolveReference(tab,value);const isChar=typeof resolvedId==='string'&&resolvedId.startsWith('char:');const media=isChar?null:library.find(m=>m.mediaId===resolvedId)||(await client.media(tab,resolvedId).catch(()=>null));const title=isChar?resolvedId.slice(5):(media?.title||String(value).replace(/^[@#]/,'')||resolvedId);await client.attach(tab,resolvedId,title,args.slot||null);}return {project_id:project,media_ids:await client.js(tab,'s.chipIds()')};}finally{await client.end(tab);}});
    if(tool==='flow_download_media_files'){
      if(Array.isArray(args.media_ids)&&args.media_ids.length){
        const tab=await client.tab();const ids=args.media_ids.map(String);const folder=String(args.folder||args.download_folder||'flow-media').replace(/^~\//,'').replace(/^\/+|\/+$/g,'');
        if(folder.split('/').includes('..'))throw new Error('Download folder cannot contain ..');
        const pad=Math.max(2,String(ids.length+(args.start_index||0)).length,ids.length>=100?3:2);const prefix=safeName(args.prefix||'');
        const t0=Date.now();const files=await client.files(tab,ids.map((id,k)=>({id,name:`~/${folder}/${String(k+1+(args.start_index||0)).padStart(pad,'0')}${prefix?'_'+prefix:''}_${safeName(id).slice(0,12)}${args.type==='video'?'.mp4':args.type==='image'?'.jpg':''}`,type:args.type})),Math.max(1,Math.min(12,args.concurrency||8)));
        await recordFlowProvenance(chrome, folder, files, { mode: 'flow_download', model: 'Nano Banana 2.1' });
        return {downloaded:files.length,requested:ids.length,folder:`~/${folder}`,seconds:+((Date.now()-t0)/1000).toFixed(1),files,errors:files.errors||[]};
      }
      if(!args.media_id&&!args.url)throw new Error('media_id, media_ids or url is required');const tab=await client.tab();const file=args.media_id?await client.file(tab,args.media_id):{...(await chrome.antigem.download({url:args.url,path:`~/${args.folder||'flow-media'}/${safeName(args.filename||'download.mp4')}`,reuse:true})),type:args.url.includes('.mp4')?'video':'image'};const saved=(await downloadFiles([file],{filename:args.filename,download_folder:args.folder||args.download_folder},0))[0];if(args.media_id&&saved){await recordFlowProvenance(chrome,args.folder||args.download_folder||'flow-media',[saved],{mode:'flow_download',model:'Nano Banana 2.1'});}return saved;
    }
    if(tool==='flow_run_page_javascript'){
      const script=args.script||args.expression||args.code;if(typeof script!=='string'||!script.trim())throw new Error('script is required');const tab=await client.tab();return client.exclusive(()=>client.evaluate(tab,source=>(0,eval)(source),[script]));
    }
    return {__unhandled:true};
  }
  return {call};
}
