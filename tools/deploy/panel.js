const $ = id => document.getElementById(id);
const words = {
  title:['Déploiement','Deployment','部署中心'], local:['Local','Local','本机连接正常'],
  offline:['Déconnecté','Disconnected','面板已断开'],
  deploy:['Installer sur ce Mac','Deploy on this Mac','本机部署'], export:['Transférer','Transfer to another Mac','导出换机包'],
  deployTitle:['Combat natif sur Mac','Native battles on Mac','部署原生战斗环境'],
  exportTitle:['Créer une archive privée','Create a private runtime archive','导出本机运行资源'],
  deployStart:['Déployer','Deploy now','一键部署'], exportStart:['Exporter le ZIP','Export ZIP','导出 ZIP'],
  folder:['Ouvrir le dossier','Show folder','打开项目目录'], open:['Ouvrir le jeu','Open viewer','打开战斗界面'],
  steps:['Étapes','Progress','阶段进度'], log:['Journal en direct','Live log','实时日志'],
  copy:['Copier','Copy','复制'], copied:['Copié','Copied','已复制'], download:['Télécharger','Download','下载日志'],
  system:['Vérifier le Mac','Check system','系统与端口检查'], resources:['Importer les ressources','Import runtime','运行资源导入'],
  verify:['Vérifier les fichiers','Verify assets & data','数据与贴图校验'], python:['Préparer Python','Set up Python','Python 环境准备'],
  docker:['Préparer Docker','Prepare Docker','Docker 与虚拟机'], launch:['Démarrer le moteur','Start native engine','原生战斗启动'],
  viewer:['Tester la page','Check viewer','页面与阵型检查'],bridge:['Vérifier le moteur','Verify bridge','适配层校验'],
  pack:['Créer et vérifier le ZIP','Build & check ZIP','打包与完整性检查'],
  ready:['Prêt','Ready','就绪'], idle:['En attente','Waiting','等待开始'], pending:['En attente','Pending','待执行'],
  done:['Terminé','Complete','已完成'], running:['En cours','Running','进行中'], failed:['Échec','Failed','失败'],
  retry:['Réessayer','Retry','重新执行'], again:['Revérifier','Check again','重新检查'],
  deployDone:['Le serveur est prêt','Native viewer is ready','原生战斗环境已就绪'],
  exportDone:['Archive vérifiée','Archive verified','换机包已生成并校验'],
  keep:['Réutilisation des fichiers existants.','Existing resources will be reused.','已发现本地资源，将优先复用。'],
  found:['Archive détectée. Import sans écrasement.','Archive detected. Existing files will be kept.','已找到换机包，将只导入缺失资源。'],
  need:['Placez {name} à la racine du projet.','Place {name} in the project folder.','请先将 {name} 放到项目根目录。'],
  packages:['Si nécessaire, installation via Homebrew et pip.','Missing tools may be installed via Homebrew and pip.','缺少依赖时将使用 Homebrew 和 pip 安装。'],
  private:['Données, images, API 34 et moteur. Sans APK ni sauvegardes. Usage privé uniquement.', 'Includes data, art, API 34 and the bridge. No APK or saves. For personal transfer only.', '包含数据、贴图、API 34 和战斗适配层，不含 APK、个人阵型或配兵。仅限本人换机使用。'],
  move:['Copiez {name} à la racine du nouveau projet, sans le décompresser.','Copy {name} into the new checkout without unzipping it.','把 {name} 复制到新 Mac 的项目根目录，无需解压。'],
  live:['Gardez le Terminal ouvert. Un serveur existant ne sera pas redémarré.', 'Keep Terminal open. An existing server will not be restarted.', '请保持启动终端开启。已在运行的同目录服务不会重启。'],
  hint:['Voir la dernière erreur, corriger puis réessayer.','Fix the error shown below and retry.','请按下方提示处理后重试，已完成的资源会保留。'],
  sysHelp:['Mac Apple Silicon requis. Vérifiez le port 8795.', 'Requires Apple Silicon. Check for another server on port 8795.', '请使用 Apple Silicon Mac，并检查 8795 是否被其他项目占用。'],
  envHelp:['Vérifiez Homebrew, le réseau et le journal.', 'Check Homebrew, the network and the log.', '请检查 Homebrew、网络及日志中的依赖错误。'],
  fileHelp:['Vérifiez les fichiers locaux. Utilisez un nouveau dossier si nécessaire.', 'Check local resources. If incomplete, import into a fresh checkout.', '请核对本地文件。如目录残缺，请在全新检出目录导入，部署器不会覆盖原目录。'],
  zipHelp:['Déplacez le ZIP existant et vérifiez l’espace libre.', 'Move any existing ZIP and check free space.', '如已有同名 ZIP，请先移走，并确认磁盘空间足够。'],
  wait:['Prêt. Aucun changement avant le démarrage.', 'Ready. Nothing changes until you start.', '等待开始，尚未修改本机环境。'],
  place:['Dossier','Folder','项目目录'], file:['Archive','Archive','换机包'],
  current:['Étape','Step','正在执行'], stopped:['Arrêt à l’étape','Failed at','部署中断'],
  reconnect:['Vérifiez le Terminal et relancez 一键部署.command.', 'Check Terminal or reopen 一键部署.command.', '请检查终端是否运行，或重新打开「一键部署.command」。'],
};
let lang = 'zh-CN', mode = 'deploy', state, jobKey, sending = false, online = false;
const t = key => words[key][['fr','en','zh-CN'].indexOf(lang)].replace('{name}', state?.name ?? '');
function language() {
  lang = $('lang').value;
  document.documentElement.lang = lang;
  document.title = 'COCHelper · ' + t('title');
  document.querySelectorAll('[data-key]').forEach(el => el.textContent = t(el.dataset.key));
  draw();
}
function draw() {
  $('connection').textContent = t(online ? 'local' : 'offline');
  $('connection').classList.toggle('off', !online);
  $('start').disabled = !online || sending || state?.status === 'running';
  $('folder').disabled = !online;
  if (!online) {
    $('message').hidden = false;
    $('message').textContent = t('reconnect');
    return;
  }
  const active = state.mode === mode;
  const status = active ? state.status : 'idle';
  const steps = state.plans[mode];
  const step = active ? state.step : -1;
  const done = status === 'done', running = status === 'running', failed = status === 'failed';
  const key = steps[step], progress = done ? steps.length : Math.max(0, step);
  const pct = Math.floor(100 * (progress + (running ? state.fraction : 0)) / steps.length);
  for (const id of Object.keys(state.plans)) {
    $(id).setAttribute('aria-pressed', mode === id);
    $(id).disabled = running || sending;
  }
  $('title').textContent = running || failed ? t(failed ? 'stopped' : 'current') + ' · ' + t(key) : t(mode + (done ? 'Done' : 'Title'));
  const intro = mode === 'export' ? t('private') : t(state.installed ? 'keep' : state.bundle ? 'found' : 'need') + ' ' + t('packages');
  $('description').textContent = done ? t(mode === 'export' ? 'move' : 'live') : failed ? t('hint') : intro;
  $('start').textContent = running ? t('running') + ' · ' + pct + '%' : failed ? t('retry') : done ? t('again') : t(mode + 'Start');
  $('start').hidden = done && mode === 'export';
  $('start').classList.toggle('secondary', done);
  $('open').hidden = !done || mode !== 'deploy';
  $('open').href = 'http://127.0.0.1:8795/?lang=' + lang;
  $('message').hidden = !failed;
  if (failed) {
    const help = {system:'sysHelp',python:'envHelp',docker:'envHelp',resources:state.bundle?'fileHelp':'need',verify:'fileHelp',bridge:'fileHelp',pack:'zipHelp'};
    $('message').textContent = t(mode === 'export' && state.bundle ? 'zipHelp' : help[key] || 'hint') + ' ' + state.log.at(-1);
  }
  $('count').textContent = `${progress} / ${steps.length}  ·  ${pct}%`;
  $('meter').value = pct;
  $('list').replaceChildren(...steps.map((key,i) => {
    const li = document.createElement('li'), icon = document.createElement('i'), detail = document.createElement('small');
    li.className = i < progress ? 'done' : i === step ? status : 'pending';
    icon.textContent = li.className === 'done' ? '✓' : li.className === 'failed' ? '!' : i+1;
    detail.textContent = t(li.className);
    li.append(icon,t(key),detail);
    return li;
  }));
  const lines = active && state.log.length ? state.log : [t('wait'), '', t('place') + '  ' + state.root, t('file') + '  ' + state.name];
  const out = $('output');
  const rendered = lang + ':' + lines.join('\n');
  if (out.lastRender !== rendered) {
    out.lastRender = rendered;
    const follow = out.scrollTop + out.clientHeight >= out.scrollHeight - 20;
    out.replaceChildren(...lines.map((line,i) => {
      const el = document.createElement('span');
      if (/^\d\d:/.test(line)) {
        const time = document.createElement('time');
        time.textContent = line.slice(0,10); el.append(time); line = line.slice(10);
      }
      line = line.replace(/^\[(\d+\/\d+)\] (\w+)$/, (_,count,label) => `[${count}] ${t(label)}`);
      el.className = line.startsWith('ERROR') ? 'error' : line.startsWith('[') || line.includes('✓') ? 'accent' : '';
      el.append(line + (i < lines.length-1 ? '\n' : ''));
      return el;
    }));
    if (follow || status === 'idle') out.scrollTop = out.scrollHeight;
  }
  $('status').textContent = t(status); $('status').className = status;
  const seconds = active ? state.elapsed : 0;
  $('elapsed').textContent = [Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':');
  $('download').hidden = !active || !state.log.length;
  $('where').textContent = (active && state.file) || state.root;
}
async function update() {
  const response = await fetch('/state');
  if (!response.ok) throw Error(response.status);
  state = await response.json(); online = true;
  if (state.file !== jobKey || state.status === 'running') mode = state.mode;
  jobKey = state.file;
}
async function poll() {
  try { await update(); } catch { online = false; }
  draw();
  setTimeout(poll, state?.status === 'running' ? 350 : 1200);
}
async function post(action) {
  sending = true; draw();
  try {
    const res = await fetch('/' + action, {method:'POST',headers:{'X-COCHelper':'1'}});
    if (!res.ok && res.status !== 409) throw Error(res.status);
    await update();
  } catch { online = false; }
  finally { sending = false; draw(); }
}
$('start').onclick = () => post(mode);
$('folder').onclick = () => post('folder');
$('copy').onclick = async () => {
  try { await navigator.clipboard.writeText($('output').textContent); $('copy').textContent = t('copied'); }
  catch { window.getSelection().selectAllChildren($('output')); }
  setTimeout(()=> $('copy').textContent = t('copy'), 1500);
};
for (const id of ['export','deploy']) $(id).onclick = () => { mode = id; draw(); };
$('lang').onchange = () => { localStorage.setItem('lang',$('lang').value); language(); };
const saved = localStorage.getItem('lang');
if (['zh-CN','fr','en'].includes(saved)) $('lang').value = saved;
language(); poll();
