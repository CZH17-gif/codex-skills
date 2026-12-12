const pluginID = "local-bilingual-outline@reader.local";
const jobs = new Map();
const views = new WeakMap();
let active = false;
const ns = "http://www.w3.org/1999/xhtml";

// The builder embeds the selected interpreter and the portable worker.
const pythonPath = __PYTHON_PATH__;
const workerSource = __WORKER_SOURCE__;
const onlineHeadings = __ONLINE_HEADINGS__;
let workspace;

async function prepareWorkspace() {
  // Rebuild earlier outlines with the revised first-page heading detector.
  const dir = PathUtils.join(Zotero.DataDirectory.dir, "tools", "bilingual-outline-v3");
  await IOUtils.makeDirectory(dir, {ignoreExisting: true});
  const worker = PathUtils.join(dir, "outline.py");
  await IOUtils.writeUTF8(worker, workerSource, {tmpPath: worker + ".tmp"});
  return {dir, worker};
}

async function headings(item) {
  const path = await item.getFilePathAsync();
  const stat = await IOUtils.stat(path);
  workspace ??= prepareWorkspace().catch(error => {workspace = null; throw error});
  const {dir,worker} = await workspace;
  const dest = PathUtils.join(dir, (onlineHeadings ? "online-" : "local-") + item.libraryID + "-" + item.key + "-" + stat.lastModified + "-" + stat.size + ".json");
  if (await IOUtils.exists(dest)) {
    const cached = await IOUtils.readJSON(dest);
    if (cached.complete || !onlineHeadings) return cached;
  }
  if (!jobs.has(dest)) {
    const run = async () => {
      await Zotero.Utilities.Internal.exec(pythonPath, [worker,path,dest,...(onlineHeadings ? ["--online"] : [])]);
      return IOUtils.readJSON(dest);
    };
    jobs.set(dest, run().finally(() => jobs.delete(dest)));
  }
  return jobs.get(dest);
}

function labelParts(row) {
  const parts = row.title.split(/\s{2,}\/\s{2,}/);
  const numbered = /^((?:[IVXLCDM]+|[A-Z])\.|\d+(?:\.\d+)*\.?)\s+/;
  const match = parts.map(text => text.match(numbered)).find(Boolean);
  const strip = text => match && text.startsWith(match[1] + " ") ? text.slice(match[1].length).trim() : text.trim();
  return {number: match?.[1] || "", primary: strip(parts[0]), secondary: parts.slice(1).map(strip).join(" / ")};
}

function render(panel, result, reader) {
  const doc = panel.ownerDocument;
  const element = (tag, cls, text) => {
    const node = doc.createElementNS(ns, tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  panel.replaceChildren();
  const style = element("style");
  style.textContent = `
#local-bilingual-outline-panel {font:13px/1.4 system-ui,sans-serif;--bo-line:color-mix(in srgb,currentColor 15%,transparent);--bo-muted:color-mix(in srgb,currentColor 73%,transparent);--bo-accent:var(--accent-blue,#3575be)}
#local-bilingual-outline-panel .bo-head {display:flex;justify-content:space-between;align-items:baseline;position:sticky;top:0;z-index:1;background:var(--material-background,Canvas);padding:9px 12px 8px;border-bottom:1px solid var(--bo-line);font-weight:650}
#local-bilingual-outline-panel .bo-head small {color:var(--bo-muted);font-size:11px;font-weight:normal}
#local-bilingual-outline-panel .bo-list {padding:2px 5px 10px}
#local-bilingual-outline-panel .bo-group {margin:0}
#local-bilingual-outline-panel .bo-list > .bo-group + .bo-group {border-top:1px solid var(--bo-line)}
#local-bilingual-outline-panel .bo-row {display:grid;grid-template-columns:18px minmax(0,1fr);align-items:start;border-radius:4px;margin:2px 0;border-inline-start:3px solid transparent}
#local-bilingual-outline-panel .bo-row:hover {background:color-mix(in srgb,currentColor 6%,transparent)}
#local-bilingual-outline-panel .bo-row.current {border-inline-start-color:var(--bo-accent);background:color-mix(in srgb,var(--bo-accent) 13%,transparent)}
#local-bilingual-outline-panel button {display:block;font:inherit;white-space:normal;height:auto;min-height:0;min-width:0;color:inherit;background:transparent;border:0;border-radius:3px;cursor:pointer;box-sizing:border-box}
#local-bilingual-outline-panel button:focus-visible {outline:2px solid var(--bo-accent);outline-offset:-2px}
#local-bilingual-outline-panel .bo-toggle {width:18px;height:28px;margin-top:2px;padding:0;display:grid;place-items:center}
#local-bilingual-outline-panel .bo-toggle::before {content:"";width:5px;height:5px;border:solid var(--bo-muted);border-width:0 1.5px 1.5px 0;transform:rotate(-45deg)}
#local-bilingual-outline-panel .bo-toggle[aria-expanded="true"]::before {transform:rotate(45deg)}
#local-bilingual-outline-panel .bo-link {grid-column:2;display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:7px;width:100%;padding:7px 7px 7px 0;text-align:start;line-height:1.4}
#local-bilingual-outline-panel .bo-title {grid-column:1;overflow-wrap:anywhere;font-size:14px;font-weight:650}
#local-bilingual-outline-panel .bo-number {font-size:11px;font-weight:550;color:var(--bo-muted);margin-inline-end:5px}
#local-bilingual-outline-panel .bo-page {grid-column:2;grid-row:1;color:var(--bo-muted);font-size:12px;font-variant-numeric:tabular-nums;padding-top:1px}
#local-bilingual-outline-panel .bo-en {grid-column:1/-1;margin-top:2px;color:var(--bo-muted);font-size:11.5px;line-height:1.35;overflow-wrap:anywhere}
#local-bilingual-outline-panel .bo-children {margin:0 0 4px 12px;border-inline-start:1px solid var(--bo-line)}
#local-bilingual-outline-panel .bo-children .bo-title {font-size:13px;font-weight:500}
#local-bilingual-outline-panel .bo-children .bo-link {padding-block:5px}
#local-bilingual-outline-panel [hidden] {display:none!important}`;
  panel.append(style);
  const head = element("div","bo-head","章节目录");
  head.append(element("small","", "页码"));
  const list = element("div","bo-list");
  panel.append(head,list);
  if (!result.rows.length) {
    list.textContent = "未识别到章节标题。扫描件可能需要文字识别。";
    return;
  }
  const entries=[], parents=[];
  let selected=null;
  function highlight(index) {
    let entry=entries[index];
    for (let ancestor=entry?.parent; ancestor; ancestor=ancestor.parent) {
      if (ancestor.children.hidden) entry=ancestor;
    }
    if (!entry || selected===entry) return;
    selected?.header.classList.remove("current");
    selected?.button.removeAttribute("aria-current");
    entry.header.classList.add("current");
    entry.button.setAttribute("aria-current","location");
    selected=entry;
  }
  let currentIndex=0;
  let followPage=true;
  for(const [i,row] of result.rows.entries()){
    while(parents.length && parents.at(-1).level>=row.level) parents.pop();
    const parent=parents.at(-1);
    const group=element("div","bo-group"), header=element("div","bo-row");
    const children=element("div","bo-children");
    children.hidden=true;
    const button=element("button","bo-link");
    const {number,primary,secondary}=labelParts(row);
    const title=element("span","bo-title");
    if(number) title.append(element("span","bo-number",number));
    title.append(doc.createTextNode(primary));
    button.append(title,element("span","bo-page",String(row.page)));
    if(secondary) button.append(element("span","bo-en",secondary));
    button.title=row.title+"（PDF 第 "+row.page+" 页）";
    if(result.rows[i+1]?.level>row.level){
      const arrow=element("button","bo-toggle");
      arrow.setAttribute("aria-label","展开或折叠："+primary);
      arrow.setAttribute("aria-expanded","false");
      arrow.onclick=()=>{children.hidden=!children.hidden;arrow.setAttribute("aria-expanded",String(!children.hidden));highlight(currentIndex)};
      header.append(arrow);
    }
    button.onclick=async()=>{
      followPage=false; currentIndex=i; highlight(i);
      try { await reader.navigate({dest:[row.page-1,{name:"XYZ"},row.x,row.y,null]}); }
      catch(e){Zotero.logError(e)}
    };
    header.append(button);group.append(header,children);(parent?.children||list).append(group);
    const entry={header,button,children,parent,level:row.level};
    entries.push(entry);parents.push(entry);
  }
  const app=reader._internalReader?._primaryView?._iframeWindow?.PDFViewerApplication;
  const pageChanged=page=>{
    if (!followPage) return;
    if (!page || result.rows[currentIndex]?.page===page){highlight(currentIndex);return}
    const firstOnPage=result.rows.findIndex(r=>r.page===page);
    currentIndex=firstOnPage>=0 ? firstOnPage : Math.max(0,result.rows.findLastIndex(r=>r.page<page));
    highlight(currentIndex);
  };
  pageChanged(app?.page || reader._internalReader?._state?.primaryViewStats?.pageIndex+1 || 1);
  if(app?.eventBus){
    const listener=e=>pageChanged(e.pageNumber);
    app.eventBus.on("pagechanging",listener);
    const resume=()=>{followPage=true};
    const docTargets=[app.pdfViewer?.container?.ownerDocument,doc].filter(Boolean);
    const events=["wheel","pointerdown","touchstart","keydown"];
    const onInput=e=>{if (!panel.contains(e.target)) resume()};
    for(const target of docTargets) for(const type of events) target.addEventListener(type,onInput,true);
    views.get(reader).disconnect=()=>{
      app.eventBus.off("pagechanging",listener);
      for(const target of docTargets) for(const type of events) target.removeEventListener(type,onInput,true);
    };
  }
  if(!result.complete) list.append(doc.createTextNode("部分标题暂显示原文。"));
}

async function attach(reader){
  if (!reader || views.has(reader) || !reader._item?.isPDFAttachment()) return;
  views.set(reader,{});
  try{
    await reader._initPromise;
    const doc=reader._iframeWindow.document;
    let bar,side;
    for(let i=0;i<60&&active;i++){
      bar=doc.querySelector("#sidebarContainer .sidebar-toolbar .start");
      side=doc.getElementById("sidebarContent");
      if (bar && side) break;
      await Zotero.Promise.delay(150);
    }
    if(!active||!bar||!side){views.delete(reader);return}
    const button=doc.createElementNS(ns,"button");
    button.id="local-bilingual-outline-tab";button.textContent="中英";button.title="中英大纲";button.setAttribute("aria-label","中英大纲");
    button.style.cssText="width:auto;min-width:37px;font-size:12px;font-weight:600";
    bar.append(button);
    const panel=doc.createElementNS(ns,"div");
    panel.id="local-bilingual-outline-panel";panel.setAttribute("aria-label","中英章节目录");
    panel.style.cssText="position:absolute;inset:0;overflow:auto;z-index:5;background:var(--material-background,#fff);color:var(--fill-primary,#222);padding:0;font-size:13px;box-sizing:border-box";
    if(doc.defaultView.getComputedStyle(side).position==="static") side.style.position="relative";
    side.append(panel);
    let chosen=true;
    const select=(ev)=>{
      const target=ev.target.closest("button");
      if(!target)return;
      chosen=target===button;
      panel.hidden=!chosen;button.classList.toggle("active",chosen);
    };
    bar.addEventListener("click",select,true);
    button.classList.add("active");
    panel.textContent="正在读取章节标题…";
    views.set(reader,{button,panel,bar,select});
    try {
      const result=await headings(reader._item);
      if(active && panel.isConnected) render(panel,result,reader);
    }catch(e){panel.textContent="未能生成大纲。请重新打开 PDF 重试。";Zotero.logError(e)}
  }catch(e){views.delete(reader);Zotero.logError(e)}
}
function onToolbar({reader}){attach(reader)}
async function startup(){
  active=true;
  await Zotero.initializationPromise;
  Zotero.Reader.registerEventListener("renderToolbar",onToolbar,pluginID);
  for(const r of Zotero.Reader._readers) attach(r);
}
function shutdown(){
  active=false;
  Zotero.Reader.unregisterEventListener("renderToolbar",onToolbar);
  for(const r of Zotero.Reader._readers){ const v=views.get(r); if(!v)continue;
    v.disconnect?.();v.bar?.removeEventListener("click",v.select,true);v.button?.remove();v.panel?.remove();
  }

}
function install(){}
function uninstall(){}
