import {api, t} from "./i18n.js";
import {guestKey} from "./guest.js";
import {exportProject, FORMAT, readProject} from "./village-model.js";
import {matchPhoto} from "./village-art.js";
import {photoGrid, photoPlacements} from "./village-depth.js";

const limit = 2 * 1024 * 1024;
const prefix = guestKey("playground:open-layout:");
const onlinePrefix = guestKey("playground:online-layout:");

function sourceUrl(mode, endpoint, {layoutId, key}) {
  if (mode === "upstream") {
    return new URL(`https://raw.githubusercontent.com/NathanNT/clash-battle-engine/main/examples/villages/${key}.json`);
  }
  // The endpoint is a separate, explicit user choice. Never follow the submitted game link.
  let url;
  try { url = new URL(endpoint); } catch { throw Error(t("layout_service_invalid")); }
  if (url.protocol !== "https:" || url.username || url.password || /[?#]/.test(endpoint)) {
    throw Error(t("layout_service_invalid"));
  }
  url.searchParams.set("id", layoutId);
  return url;
}

async function fetchSnapshot(url, signal) {
  const timeout = AbortSignal.timeout(12000);
  let response, reader, bytes = 0, text = "";
  const decoder = new TextDecoder();
  try {
    response = await fetch(url, {
      credentials:"omit", redirect:"error", referrerPolicy:"no-referrer", cache:"no-store",
      signal:AbortSignal.any([signal, timeout]),
    });
    if (Number(response.headers.get("content-length")) > limit) bytes = limit + 1;
    if (response.ok && response.body && bytes === 0) {
      reader = response.body.getReader();
      while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        bytes += value.length;
        if (bytes > limit) break;
        text += decoder.decode(value, {stream:true});
      }
      text += decoder.decode();
    }
  } catch {
    throw Error(t(timeout.aborted ? "layout_online_timeout" : "layout_online_failed"));
  } finally {
    if (reader) reader.cancel().catch(() => {});
    else response?.body?.cancel().catch(() => {});
  }
  if (response.status === 404) throw Error(t("layout_online_missing"));
  if (!response.ok) throw Error(t("layout_online_failed"));
  if (bytes > limit) throw Error(t("layout_snapshot_limit"));
  return JSON.parse(text);
}

async function query(link, snapshot, signal) {
  const response = await api("/api/layout-link", {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({link, snapshot}), signal,
  });
  if (!response.headers.get("Content-Type")?.includes("application/json")) throw Error(t("catalogue_unavailable"));
  return response.json();
}

export function setupLayoutLinks(openSnapshot) {
  const el = id => document.getElementById(id);
  const input = el("layout-link"), status = el("layout-link-status");
  const mode = el("layout-source-mode"), endpoint = el("layout-endpoint"), form = el("layout-link-form");
  const add = el("add-snapshot"), file = el("snapshot-file"), download = el("export-snapshot");
  let lookup;
  function reset() {
    lookup?.abort();
    add.hidden = download.hidden = el("game-layout").hidden = true;
    el("game-layout").removeAttribute("href");
    download.onclick = null;
    status.classList.remove("is-error");
    endpoint.hidden = endpoint.disabled = mode.value !== "custom";
    form.querySelector("button").textContent = t(mode.value === "local" ? "layout_lookup" : "layout_lookup_online");
    status.textContent = t({local:"layout_link_hint", upstream:"layout_github_hint", custom:"layout_service_hint"}[mode.value]);
  }
  async function resolve(selected) {
    reset();
    lookup = new AbortController();
    const {signal} = lookup, link = input.value;
    const online = !selected && mode.value !== "local";
    let canAdd = !!selected, source;
    status.textContent = t(online ? "layout_online_wait" : "preparing_village");
    try {
      if (selected && selected.size > limit) throw Error(t("layout_snapshot_limit"));
      const snapshot = selected ? JSON.parse((await selected.text()).replace(/^\uFEFF/, "")) : undefined;
      let result = await query(link, snapshot, signal);
      if (signal.aborted) return;
      if (result.layoutId) {
        el("game-layout").href = "https://link.clashofclans.com/en?action=OpenLayout&id=" + encodeURIComponent(result.layoutId);
        el("game-layout").hidden = false;
      }
      if (online && result.layoutId) {
        canAdd = true;
        source = sourceUrl(mode.value, endpoint.value.trim(), result);
        const remote = await fetchSnapshot(source, signal);
        if (signal.aborted) return;
        // The same exact-ID, object, bounds and overlap checks apply to all sources.
        result = await query(link, remote, signal);
        if (result.source !== "file") throw Error(result.error || t("layout_snapshot_invalid"));
      } else if (result.status === "unresolved") {
        canAdd = true;
        let cached;
        try {
          cached = JSON.parse(localStorage.getItem(prefix + result.layoutId) ??
                              localStorage.getItem(onlinePrefix + result.layoutId));
        } catch { cached = null; }
        if (cached) result = await query(link, cached, signal);
      }
      if (signal.aborted) return;
      if (result.status !== "resolved") throw Error(result.error || t("layout_snapshot_invalid"));
      const {document, key, th, kind, layoutId} = result;
      const loaded = await openSnapshot(document, key, th);
      if (signal.aborted) return;
      if (!loaded) throw Error(t("scene_failed"));
      status.textContent = t(source ? "layout_online_loaded" : "layout_snapshot_loaded",
        {th, kind, count:document.village.layout.objects.length, host:source?.hostname});
      add.hidden = result.source !== "file";
      download.hidden = false;
      download.onclick = () => exportProject(document, key);
      if (selected || source) {
        try {
          // Online refreshes must not silently overwrite a user's imported file.
          localStorage.setItem((selected ? prefix : onlinePrefix) + layoutId, JSON.stringify(document));
        } catch { status.textContent += " " + t("ve_storage"); }
      }
    } catch (error) {
      if (signal.aborted) return;
      add.hidden = !canAdd;
      status.classList.add("is-error");
      status.textContent = error instanceof SyntaxError ? t("invalid_json") : error.message;
    }
  }
  mode.onchange = endpoint.oninput = input.oninput = reset;
  form.onsubmit = event => { event.preventDefault(); resolve(); };
  add.onclick = () => file.click();
  file.onchange = () => {
    if (file.files[0]) resolve(file.files[0]);
    file.value = "";
  };
  reset();
}

// Visual drafts are editor projects, never server snapshots or exact-ID cache hits.
export function setupPhotoImport(getCatalogue, edit) {
  const el = id => document.getElementById("photo-"+id);
  const dialog=el("dialog"), canvas=el("canvas"), ctx=canvas.getContext("2d");
  const status=el("status"), th=el("th"), score=el("score"), file=el("file");
  let image, points, grid, hits, hall, marking, controller, catalogue, draft, ref;
  for(let i=19;i>=1;i--) th.add(new Option(String(i),i));
  el("start").hidden=false;
  el("start").onclick=()=>file.click();
  el("close").onclick=()=>dialog.close();
  dialog.onclose=()=>{
    controller?.abort();
    image?.close(); image=null;
    canvas.width=canvas.height=1;
  };
  function paint(items=[]) {
    ctx.clearRect(0,0,canvas.width,canvas.height);
    ctx.drawImage(image,0,0);
    const unit=Math.max(1,canvas.width/1000);
    if(grid) {
      const line=(x,y,u,v)=>{ctx.moveTo(...grid.project(x,y));ctx.lineTo(...grid.project(u,v));};
      ctx.beginPath();
      for(let i=0;i<=44;i+=4) {line(i,0,i,44);line(0,i,44,i);}
      ctx.lineWidth=unit;
      ctx.strokeStyle="#fcfa";ctx.stroke();
      for(const p of items) {
        const {w,h,group}=catalogue.modes.home[p.key];
        ctx.beginPath();
        ctx.moveTo(...grid.project(p.x,p.y));
        ctx.lineTo(...grid.project(p.x+w,p.y));
        ctx.lineTo(...grid.project(p.x+w,p.y+h));
        ctx.lineTo(...grid.project(p.x,p.y+h));
        ctx.closePath();
        ctx.strokeStyle=group==="hall" ? "#fff" : group==="trap" ? "#ffab4c" : group==="wall" ? "#79dbff" : "#00ffaf";
        ctx.lineWidth=unit*1.6;ctx.stroke();
      }
    }
    for(const {x,y} of points) {
      ctx.beginPath();ctx.arc(x,y,5*unit,0,2*Math.PI);ctx.fillStyle="#fff";ctx.fill();
      ctx.strokeStyle="#152943";ctx.lineWidth=unit*2;ctx.stroke();
    }
  }
  function reset(clear=true) {
    controller?.abort();
    if(clear) points=[];
    grid=photoGrid(points);
    hits=hall=draft=null;marking=false;
    el("scan").disabled=!grid;
    el("edit").disabled=el("export").disabled=el("cutoff").hidden=el("hall").hidden=true;
    status.textContent=grid?t("photo_ready"):points.length===3?t("photo_grid"):t("photo_points",{count:points.length});
    paint();
  }
  file.onchange=async()=>{
    const chosen=file.files[0];file.value="";
    if(!chosen || dialog.open || el("start").disabled) return;
    el("start").disabled=true;
    try {
      if(!["image/png","image/jpeg","image/webp"].includes(chosen.type) || chosen.size>20*1024*1024) throw Error();
      image=await createImageBitmap(chosen);
      if(image.width*image.height>24e6) throw Error();
    } catch {
      image?.close(); image=null;
      el("start").disabled=false;
      alert(t("photo_invalid"));return;
    }
    canvas.width=image.width;canvas.height=image.height;
    const link=document.getElementById("layout-link").value.trim();
    ref=null;
    if(link) {
      try { ref=await query(link); } catch { /* A screenshot can also stand alone. */ }
    }
    el("start").disabled=false;
    th.value=String(ref?.th || Number(document.getElementById("catalog-th").value) || 19);
    score.value=score.defaultValue;
    dialog.showModal();reset();
  };
  function review() {
    const palette=catalogue.modes.home;
    const items=photoPlacements(hits,palette,Number(score.value),hall);
    const count=group=>items.filter(p=>palette[p.key].group===group).length;
    const hasHall=count("hall")===1;
    el("value").value=score.value;
    el("edit").disabled=el("export").disabled=!hasHall || items.length<2;
    status.textContent=t("photo_result",{count:items.length,walls:count("wall"),traps:count("trap")})+
      (hasHall?"":" "+t("photo_no_hall"));
    if(!items.length || (items.length===1 && hasHall)) status.textContent=t("photo_empty");
    const name=t("photo_draft")+" · "+(ref?.th===Number(th.value)?ref.layoutId:`TH${th.value}`);
    draft=hasHall && items.length>1?readProject({format:FORMAT,version:1,kind:"home",name,boards:[{id:"home",items}]},catalogue):null;
    paint(items);
  }
  canvas.onclick=e=>{
    const r=canvas.getBoundingClientRect();
    const x=(e.clientX-r.left)*canvas.width/r.width,y=(e.clientY-r.top)*canvas.height/r.height;
    if(marking) {
      const [u,v]=grid.inverse(x,y);
      if(u<2 || v<2 || u>42 || v>42) return;
      hall={key:"Town Hall",x:Math.round(u-2),y:Math.round(v-2),level:Number(th.value)};
      marking=false;review();
    } else if(points.length<3) {points.push({x,y});reset(false);}
  };
  el("reset").onclick=()=>reset();
  th.onchange=()=>reset(false);
  el("hall").onclick=()=>{marking=true;status.textContent=t("photo_mark");};
  score.oninput=()=>{marking=false;review();};
  el("scan").onclick=async()=>{
    reset(false);
    el("scan").disabled=true;
    controller=new AbortController();
    const {signal}=controller;
    try {
      catalogue=await getCatalogue();
      if(signal.aborted) return;
      const result=await matchPhoto(image,grid,catalogue.modes.home,Number(th.value),
        (done,total)=>{status.textContent=t("photo_progress",{done,total});},signal);
      if(signal.aborted) return;
      hits=result;
      el("cutoff").hidden=el("hall").hidden=false;
      review();
    } catch {
      if(!signal.aborted) { status.textContent=t("photo_error"); el("scan").disabled=false; }
    }
  };
  el("export").onclick=()=>exportProject(draft,draft.name.replaceAll(":","-"));
  el("edit").onclick=()=>{dialog.close();edit(draft);};
}
