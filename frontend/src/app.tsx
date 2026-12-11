/* Stat_obr Next — React interface. All persistent work goes through FastAPI. */
interface Project {id:string;name:string;description:string;created_at:string}
interface Dataset {id:string;name:string;current_version:number;created_at:string}
interface DatasetTable {search:string;dataset:Dataset;columns:string[];dtypes:{[key:string]:string};rows:any[];row_meta:{id:string;position:number}[];page:number;size:number;total:number;filtered:number;pages:number}
interface Edit {row_id:string;column:string;value:string|null;old:any;position:number}
interface APIMsg {detail?:string;[key:string]:any}
type Section = 'descriptive'|'quick'|'workflow'|'dictionary'|'stat-design'|'research-core'|'overview'|'data'|'quality'|'matching'|'analysis'|'pathology'|'groups'|'studies'|'reports'|'history'|'identity'|'visits'|'settings';
interface State {
  importFile:File|null;
  projects:Project[]; datasets:Dataset[]; projectId:string; datasetId:string; section:Section;
  table:DatasetTable|null; audit:any; versions:any[]; groups:any[]; reports:any[]; studies:any[];
  actions:any[]; identity:any; visits:string[][]; pairedRuns:any[]; repeatedRuns:any[];
  loading:boolean; busy:boolean; notice:string; error:string; search:string; page:number; pageSize:number;
  createProjectOpen:boolean; newName:string; newDescription:string; uploadBusy:boolean;
  selectedCell:{row_id:string;column:string;old:any;position:number}|null; editValue:string; edits:Edit[]; editPreview:any;
  groupName:string; groupColumn:string; groupValue:string; groupJoin:string; groupConditions:{column:string;operator:string;value:string;lower:string;upper:string}[]; groupPreview:any;
  studyName:string; studyQuestion:string;studyHypothesis:string;studyDesign:string;studyGroupIds:string[];studyReportIds:string[];
  analysisColumns:string[]; analysisPaired:boolean; analysisAllowIdentifiers:boolean; analysisChart:string;analysisPreview:any; analysisTitle:string;
  matchLeft:string;matchRight:string;matchLeftField:string;matchRightField:string;matchKind:string;matchMode:string;matchCutoff:number;
  matchCandidates:any[];matchSelected:string[];matchPreview:any;
  identPatient:string;identVisit:string;identMeasurement:string;identAudit:any;
  longitudinalOutcome:string;longitudinalMethod:string;visitsSelected:string[];posthoc:boolean;visitPreview:any;
  doctor:any;mobileNavOpen:boolean;expertNavOpen:boolean;
  pathologyColumns:string[];pathologyOutcomes:string[];pathologyMinGroup:number;pathologyPreview:any;
  duplicateMode:string; duplicateColumns:string[];duplicateName:string;duplicateCutoff:number;duplicates:any[];selectedDuplicates:string[];duplicateVersion:number;duplicateCount:number;duplicateTruncated:boolean;
  replacementColumn:string;replacementOld:string;replacementNew:string;replacementPreview:any;replacementSuggestions:any[];replacementSuggestionsNew:any[];
  imputeColumn:string;imputeMethod:string;imputeValue:string;imputePreview:any;sidebarHidden:boolean;
  limitColumn:string;limitLow:string;limitHigh:string;limitPreview:any;
  missingMulti:boolean;missingSelected:string[]|null;missingMode:'any'|'all';missingIncludeBlank:boolean;missingPreview:any;missingAction:'fill'|'delete';
}
const icons:{[key:string]:string}={
 overview:'M3 3h7v7H3z M14 3h7v7h-7z M14 14h7v7h-7z M3 14h7v7H3z',
 data:'M3 5h18v14H3z M3 10h18 M3 15h18 M9 5v14',
 quality:'M9 12l2 2 4-4 M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20',
 matching:'M4 7h12 M12 3l4 4-4 4 M20 17H8 M12 13l-4 4 4 4',
 analysis:'M3 21h18 M7 17v-6 M12 17V5 M17 17v-9',
 pathology:'M9 3h6 M10 3v7L4 20h16l-6-10V3 M8 15h8',
 groups:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M22 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75',
 studies:'M9 3h6 M10 3v7L4 20h16l-6-10V3 M7 15h10',
 reports:'M7 3h8l4 4v14H7z M15 3v5h4 M10 12h6 M10 16h6',
 history:'M3 12a9 9 0 1 0 3-6.7 M3 3v6h6 M12 7v5l4 2',
 settings:'M12 3v2 M12 19v2 M4.2 7l1.7 1 M18.1 16l1.7 1 M3 12h2 M19 12h2 M4.2 17l1.7-1 M18.1 8l1.7-1 M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8',
 identity:'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z M9 12l2 2 4-4',
 visits:'M5 5h14v14H5z M5 10h14 M10 5v14 M15 5v14',
 plus:'M12 5v14 M5 12h14', search:'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16 M17 17l5 5',
 upload:'M12 16V3 M7 8l5-5 5 5 M4 17v4h16v-4', download:'M12 3v13 M7 11l5 5 5-5 M4 17v4h16v-4',
 chevron:'M9 18l6-6-6-6', check:'M5 12l4 4L19 6', close:'M18 6L6 18 M6 6l12 12',
 refresh:'M20 7v5h-5 M4 17v-5h5 M6 9a7 7 0 0 1 12-2l2 5 M4 12l2 5a7 7 0 0 0 12 1',
 shield:'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
 alert:'M12 3L2 21h20z M12 9v5 M12 17h.01',
 file:'M6 3h8l4 4v14H6z M14 3v5h4', arrow:'M5 12h14 M13 6l6 6-6 6'
};
function I({n,size=18}:{n:string;size?:number}) {return <svg width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" viewBox="0 0 24 24" aria-hidden="true"><path d={icons[n]||icons.file}/></svg>}
const pFmt=(x:any)=> x===null||x===undefined?'—': (x>0&&x<0.001?'< 0,001':fmt(x));
const exactCell=(x:any)=>x===null||x===undefined?'—':String(x);
const fmt=(x:any)=> x===null||x===undefined||x===''?'—':(typeof x==='number'&&isFinite(x)?Number(x.toFixed(4)).toLocaleString('ru-RU'):String(x));
const u=(pid:string,did?:string,rest:string='')=>'/api/projects/'+encodeURIComponent(pid)+(did?'/datasets/'+encodeURIComponent(did):'')+rest;
// A server page is bound to its login session; stale browser tabs cannot
// accidentally read or write another user's workspace after account switching.
const cloudBinding=document.querySelector('meta[name="statobr-cloud-binding"]')?.getAttribute('content')||'';
const uiMemory=new Map<string,string>();
const uiLocalStorage={getItem:(key:string)=>cloudBinding?(uiMemory.get(key)??null):window.localStorage.getItem(key),setItem:(key:string,value:string)=>{if(cloudBinding)uiMemory.set(key,value);else window.localStorage.setItem(key,value);}};
function cloudHeaders():{[key:string]:string}{return cloudBinding?{'X-Statobr-Page':cloudBinding}:{};}
function cloudDownloadUrl(path:string){return cloudBinding?path+(path.includes('?')?'&':'?')+'page_binding='+encodeURIComponent(cloudBinding):path;}
async function api(path:string,method:string='GET',data?:any):Promise<any> {
 const config:any={method,headers:cloudHeaders()};
 if(data!==undefined){ config.headers['Content-Type']='application/json';config.body=JSON.stringify(data); }
 const r=await fetch(path,config);const raw=await r.text();let val:any={};try{val=JSON.parse(raw);}catch{val={detail:raw.slice(0,300)};}
 if(!r.ok)throw new Error(val.detail||'HTTP '+r.status);
 return val;
}
// Common transfer log: file contents and research data are never stored here.
type TransferEntry={id:string;name:string;kind:string;phase:string;received:number;total:number|null;at:number;detail?:string;rate?:number};
let transferEntries:TransferEntry[]=[];
try{const saved=JSON.parse(uiLocalStorage.getItem('statobr-transfer-log-v1')||'[]');if(Array.isArray(saved))transferEntries=saved.slice(0,40).map((v:any)=>({...v,phase:['running','processing'].includes(v.phase)?'interrupted':v.phase}));}catch{}
function transferChange(id:string,changes:Partial<TransferEntry>){transferEntries=transferEntries.map(v=>v.id===id?{...v,...changes}:v);try{uiLocalStorage.setItem('statobr-transfer-log-v1',JSON.stringify(transferEntries.slice(0,40).map(v=>({...v,name:['preview','import'].includes(v.kind)?'Файл исследования':v.name,detail:undefined}))));}catch{}window.dispatchEvent(new Event('statobr-transfer'));}
function transferStart(name:string,kind:string,total:number|null=null){const id=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);transferEntries=[{id,name,kind,total,received:0,phase:'running',at:Date.now()},...transferEntries].slice(0,40);transferChange(id,{});return id;}
function transferBytes(n:any){if(n===null||n===undefined||!Number.isFinite(Number(n)))return '—';const v=Number(n);return v<1024?v+' Б':v<1048576?(v/1024).toFixed(1)+' КиБ':(v/1048576).toFixed(2)+' МиБ';}
function handoffFile(blob:Blob,name:string,id?:string){const key=id||transferStart(name,'export',blob.size);const url=URL.createObjectURL(blob);try{const a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();transferChange(key,{name,phase:'handed-off',received:blob.size,total:blob.size,detail:'Передано браузеру. Папка сохранения определяется настройками браузера.'});}catch(e){transferChange(key,{phase:'failed',detail:String(e)});throw e;}finally{setTimeout(()=>URL.revokeObjectURL(url),30000);}}
async function trackedDownload(path:string,name:string){
 const id=transferStart(name,'download');const limit=64*1024*1024;let received=0;
 const delegate=()=>{const a=document.createElement('a');a.href=cloudDownloadUrl(path);a.download=name;document.body.appendChild(a);a.click();a.remove();transferChange(id,{phase:'handed-off',received:0,total:null,rate:0,detail:'Большой файл: передан менеджеру загрузок браузера; конечная папка и прогресс доступны там.'});};
 try{transferChange(id,{phase:'processing',detail:'Сервер готовит файл…'});const r=await fetch(path,{headers:cloudHeaders()});if(!r.ok)throw new Error('HTTP '+r.status);
 const header=r.headers.get('content-length');const total=header!==null&&/^\d+$/.test(header)?Number(header):null;
 if(total===null||total>limit||!r.body){await r.body?.cancel();delegate();return;}
 const reader=r.body.getReader();const chunks:Uint8Array[]=[];const started=performance.now();let last=0;
 transferChange(id,{phase:'running',total,received:0,detail:'Получение файла от сервера…'});
 while(true){const {done,value}=await reader.read();if(done)break;if(!value)continue;received+=value.byteLength;if(received>limit){await reader.cancel();delegate();return;}chunks.push(value);if(performance.now()-last>=200){last=performance.now();transferChange(id,{received,rate:Math.round(received/Math.max(.001,(last-started)/1000))});}}
 const blob=new Blob(chunks as BlobPart[],{type:r.headers.get('content-type')||'application/octet-stream'});handoffFile(blob,name,id);
 }catch(e){transferChange(id,{phase:'failed',received,detail:String(e)});}
}

const navItems:{title:string;items:{key:Section;label:string;icon:string}[]}[]=[
 {title:'НАЧАТЬ РАБОТУ',items:[{key:'overview',label:'Обзор проекта',icon:'overview'},{key:'quick',label:'Простой анализ',icon:'analysis'},{key:'descriptive',label:'Описать данные',icon:'data'},{key:'data',label:'Наборы данных',icon:'data'},{key:'quality',label:'Качество данных',icon:'quality'},{key:'reports',label:'Отчёты',icon:'reports'},{key:'dictionary',label:'Паспорт переменных',icon:'file'},{key:'matching',label:'Объединение',icon:'matching'}]},
 {title:'ИССЛЕДОВАНИЕ',items:[{key:'research-core',label:'Исследовательская среда',icon:'studies'},{key:'workflow',label:'Workflow Studio',icon:'matching'},{key:'stat-design',label:'Дизайн анализа',icon:'analysis'},{key:'analysis',label:'Аналитика',icon:'analysis'},{key:'pathology',label:'Патологии',icon:'pathology'},{key:'groups',label:'Группы',icon:'groups'},{key:'studies',label:'Гипотезы',icon:'studies'},{key:'visits',label:'Повторные визиты',icon:'visits'}]},
 {title:'ПРОЕКТ',items:[{key:'identity',label:'Идентификаторы',icon:'identity'},{key:'history',label:'История версий',icon:'history'},{key:'settings',label:'Диагностика',icon:'settings'}]}
];
function chip(label:string,type:string='neutral'){return <span className={'chip '+type}>{label}</span>}
function field(label:string,children:any,hint?:string){return <label className="field"><span>{label}</span>{children}{hint?<small>{hint}</small>:null}</label>}
function card(title:string,children:any,subtitle?:string){return <section className="panel"><header className="panel-head"><div><h3>{title}</h3>{subtitle?<p>{subtitle}</p>:null}</div></header>{children}</section>}
function qualityActions(compact:boolean,contents:any){return compact?<details className="quality-extra-tools"><summary>Другие способы проверки: дубликаты, замена значений, числовые пределы <span>Развернуть</span></summary>{contents}</details>:contents;}
function MiniChart({rows,cols,kind}:{rows:any[];cols:string[];kind:string}){
 if(!rows.length||!cols.length)return <div className="empty-compact">Нет данных для графика</div>;
 let keyx=cols[0],keyy=cols[1]||cols[0];
 const pts=rows.map(r=>({x:Number(r[keyx]),y:Number(r[keyy])})).filter(p=>Number.isFinite(p.x)&&Number.isFinite(p.y));
 if(!pts.length)return <div className="empty-compact">Для числового графика нужны числовые значения</div>;
 const w=760,h=290,pad={l:54,r:18,t:18,b:40};const innerW=w-pad.l-pad.r,innerH=h-pad.t-pad.b;
 let valuesX=pts.map(p=>p.x),valuesY=pts.map(p=>p.y);
 if(cols.length===1||kind==='hist'){
   let lo=Math.min(...valuesX),hi=Math.max(...valuesX);if(lo===hi)hi=lo+1;
   const bins=12;const buckets=Array(bins).fill(0);valuesX.forEach(v=>{const i=Math.min(bins-1,Math.floor((v-lo)/(hi-lo)*bins));buckets[i]++});
   let ymax=Math.max(1,...buckets);
   return <div className="svg-chart"><svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Гистограмма значений"><line x1={pad.l} y1={h-pad.b} x2={w-pad.r} y2={h-pad.b} className="axis"/><line x1={pad.l} y1={pad.t} x2={pad.l} y2={h-pad.b} className="axis"/>
   {buckets.map((n,i)=><rect key={i} x={pad.l+i*innerW/bins+3} y={pad.t+innerH*(1-n/ymax)} width={innerW/bins-6} height={Math.max(1,innerH*n/ymax)} rx="4" fill="#21867c" opacity=".83"/>)}
   <text x={pad.l} y={h-12} className="axis-label">{fmt(lo)}</text><text x={w-pad.r} y={h-12} textAnchor="end" className="axis-label">{fmt(hi)}</text><text x={w/2} y={h-12} textAnchor="middle" className="axis-label">{keyx}</text></svg></div>;
 }
 let xmin=Math.min(...valuesX),xmax=Math.max(...valuesX),ymin=Math.min(...valuesY),ymax=Math.max(...valuesY);
 if(xmin===xmax)xmax=xmin+1;if(ymin===ymax)ymax=ymin+1;
 const X=(v:number)=>pad.l+(v-xmin)/(xmax-xmin)*innerW, Y=(v:number)=>pad.t+(1-(v-ymin)/(ymax-ymin))*innerH;
 return <div className="svg-chart"><svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Диаграмма рассеяния">{Array.from({length:5},(_,i)=>{const y=pad.t+innerH*i/4;return <line key={i} x1={pad.l} y1={y} x2={w-pad.r} y2={y} stroke="#ecf0f1"/>})}
   <line x1={pad.l} y1={h-pad.b} x2={w-pad.r} y2={h-pad.b} className="axis"/><line x1={pad.l} y1={pad.t} x2={pad.l} y2={h-pad.b} className="axis"/>
   {pts.slice(0,400).map((p,i)=><circle key={i} cx={X(p.x)} cy={Y(p.y)} r="4" fill="#0f857c" opacity=".48"><title>{`${keyx}: ${fmt(p.x)}, ${keyy}: ${fmt(p.y)}`}</title></circle>)}
   <text x={pad.l} y={h-12} className="axis-label">{fmt(xmin)}</text><text x={w-pad.r} y={h-12} textAnchor="end" className="axis-label">{fmt(xmax)}</text><text x={w/2} y={h-12} textAnchor="middle" className="axis-label">{keyx}</text><text x={9} y={pad.t+9} className="axis-label">{keyy}</text>
   </svg></div>;
}
/* Statistical Design Engine 2.2: explicit unit, roles and reproducible runs. */
class StatisticalDesignView extends React.Component<{projectId:string;datasets:Dataset[]},any>{
 constructor(props:{projectId:string;datasets:Dataset[]}){super(props);this.state={
  programs:[],programId:'',hypotheses:[],datasetId:props.datasets[0]?.id||'',metadata:null,
  title:'Основное сравнение',design:'independent',outcome:'',condition:'',subject:'',
  level_a:'',level_b:'',alpha:'0.05',hypothesis_id:'',rationale:'',
  preview:null,plans:[],selectedPlan:'',runs:[],rebaseReview:null,busy:false,error:'',notice:''
 };}
 componentDidMount(){this.loadPrograms();if(this.state.datasetId)this.loadMetadata(this.state.datasetId);}
 componentDidUpdate(old:{projectId:string;datasets:Dataset[]}){
  if(old.projectId!==this.props.projectId){this.setState({programId:'',programs:[],plans:[],selectedPlan:'',runs:[],datasetId:this.props.datasets[0]?.id||''},()=>{this.loadPrograms();if(this.state.datasetId)this.loadMetadata(this.state.datasetId);});}
 }
 base(){return u(this.props.projectId,undefined,'/research/'+encodeURIComponent(this.state.programId)+'/designs');}
 async attempt(f:()=>Promise<any>,success='',quiet=false){this.setState({busy:true,error:'',...(quiet?{}:{notice:''})});try{const value=await f();this.setState({busy:false,...(quiet?{}:{notice:success})});return value;}catch(e:any){this.setState({busy:false,error:e.message||String(e)});return null;}}
 async loadPrograms(){const data=await this.attempt(()=>api(u(this.props.projectId,undefined,'/research')));if(!data)return;
  const chosen=this.state.programId&&data.programs.some((x:any)=>x.id===this.state.programId)?this.state.programId:(data.programs[0]?.id||'');
  this.setState({programs:data.programs,programId:chosen});if(chosen)this.loadProgram(chosen);
 }
 async loadProgram(id:string){this.setState({programId:id,preview:null,selectedPlan:'',runs:[]});const base=u(this.props.projectId,undefined,'/research/'+encodeURIComponent(id));
  const result=await this.attempt(()=>Promise.all([api(base),api(base+'/designs')]));if(result){this.setState({hypotheses:result[0].hypotheses,plans:result[1].plans,hypothesis_id:''});}
 }
 async loadMetadata(id:string){this.setState({datasetId:id,metadata:null,preview:null,selectedPlan:''});if(!id)return;
  const meta=await this.attempt(()=>api(u(this.props.projectId,id,'/design/metadata')));if(!meta)return;
  const columns=meta.columns;const numeric=columns.filter((c:any)=>c.numeric_count>=3&&!c.identifier_warning);
  const conditions=columns.filter((c:any)=>c.distinct_values>=2&&c.distinct_values<=20&&!c.identifier_warning);
  const con=conditions.find((c:any)=>/group|condition|состояни|групп|визит|положен/i.test(c.name))||conditions[0];
  const candidate=columns.find((c:any)=>c.identifier_warning&&c.name!==con?.name)||columns.find((c:any)=>/patient|subject|пациент|фио/i.test(c.name));
  const outcome=numeric.find((c:any)=>c.name!==con?.name);
  this.setState({metadata:meta,outcome:outcome?.name||'',condition:con?.name||'',subject:candidate?.name||'',
    level_a:con?.levels?.[0]||'',level_b:con?.levels?.[1]||''});
 }
 changeCondition(name:string){const column=this.state.metadata?.columns.find((c:any)=>c.name===name);this.setState({condition:name,level_a:column?.levels?.[0]||'',level_b:column?.levels?.[1]||'',preview:null});}
 spec(){const s=this.state;return {dataset_id:s.datasetId,dataset_version:s.metadata?.version,
  title:s.title,design:s.design,outcome:s.outcome,condition:s.condition,subject:s.subject,
  level_a:s.level_a,level_b:s.level_b,alpha:Number(s.alpha),
  hypothesis_id:s.hypothesis_id||null,rationale:s.rationale};}
 async inspect(){const pre=await this.attempt(()=>api(this.base()+'/preview','POST',this.spec()));if(pre)this.setState({preview:pre});}
 async create(){const saved=await this.attempt(()=>api(this.base(),'POST',this.spec()),'План сохранён, расчёт ещё не выполнен');
  if(saved){this.setState({selectedPlan:saved.id,preview:null});await this.loadPlans();await this.loadRuns(saved.id);}
 }
 async loadPlans(){const result=await this.attempt(()=>api(this.base()),'',true);if(result)this.setState({plans:result.plans});}
 async loadRuns(id:string){const result=await this.attempt(()=>api(this.base()+'/'+encodeURIComponent(id)+'/runs'),'',true);if(result)this.setState({selectedPlan:id,runs:result.runs});}
 async execute(plan:any){const result=await this.attempt(()=>api(this.base()+'/'+encodeURIComponent(plan.id)+'/runs','POST',{expected_revision:plan.revision}),
  'Расчёт выполнен по зафиксированной версии');if(result){await this.loadRuns(plan.id);await this.loadPlans();}
 }
 async reviseSource(plan:any){
  const candidate={...plan.spec,dataset_version:plan.current_dataset_version};
  const preview=await this.attempt(()=>api(this.base()+'/preview','POST',candidate));
  if(preview)this.setState({rebaseReview:{plan,preview}});
 }
 async approveRebase(){const review=this.state.rebaseReview;
  if(!review||review.preview.assessment.status!=='ready')return;
  const result=await this.attempt(()=>api(this.base()+'/'+encodeURIComponent(review.plan.id),'PUT',{
   expected_revision:review.plan.revision,spec:review.preview.spec}),
   'Новая ревизия утверждена по текущей таблице; предыдущие расчёты сохранены');
  if(result){this.setState({rebaseReview:null});await this.loadPlans();await this.loadRuns(review.plan.id);}
 }
 render(){const s=this.state,meta=s.metadata;
  const condition=meta?.columns.find((c:any)=>c.name===s.condition);
  const numeric=meta?.columns.filter((c:any)=>c.numeric_count>=3)||[];
  const selected=s.plans.find((p:any)=>p.id===s.selectedPlan);
  return <div className="stat-design-workspace">
   {s.error?<div className="toast error" role="alert"><I n="alert"/><span>{s.error}</span><button onClick={()=>this.setState({error:''})}>×</button></div>:null}
   {s.notice?<div className="toast success"><I n="check"/><span>{s.notice}</span></div>:null}
   <div className="research-hero"><div><span className="eyebrow">STATISTICAL DESIGN ENGINE · 2.2</span><h2>Конструктор статистического дизайна</h2><p>Сначала единица наблюдения, фактор и показатель. Затем проверка применимости, фиксация плана и воспроизводимый расчёт.</p></div><div className="research-hero-tag"><I n="shield" size={17}/> Не подбирает тест по p-value</div></div>
   {!s.programs.length?<div className="empty-card"><I n="studies" size={28}/><h2>Сначала создайте исследовательскую программу</h2><p>Статистический план относится к конкретной программе и, при необходимости, к её гипотезе. Создайте её в разделе «Исследовательская среда».</p></div>:
   <div className="stat-design-body"><div className="two-cols left-wide">
    <section className="panel stat-design-form"><header className="panel-head"><div><h3>Параметры исследовательской задачи</h3><p>Выбранный метод будет зафиксирован до получения статистического результата</p></div></header>
     <div className="stat-form-grid">
      {field('Исследовательская программа',<select aria-label="Программа дизайна" value={s.programId} onChange={(e:any)=>this.loadProgram(e.target.value)}>{s.programs.map((p:any)=><option key={p.id} value={p.id}>{p.name}</option>)}</select>)}
      {field('Набор данных',<select aria-label="Источник дизайна" value={s.datasetId} onChange={(e:any)=>this.loadMetadata(e.target.value)}>{this.props.datasets.map(x=><option key={x.id} value={x.id}>{x.name} · v{x.current_version}</option>)}</select>)}
      {field('Название статистического плана',<input value={s.title} aria-label="Название статистического плана" onChange={(e:any)=>this.setState({title:e.target.value,preview:null})}/>)}
      {field('Структура наблюдений',<select aria-label="Дизайн наблюдений" value={s.design} onChange={(e:any)=>this.setState({design:e.target.value,preview:null})}><option value="independent">Независимые пациенты · Welch</option><option value="paired">Два измерения одного пациента · парный t</option></select>)}
      {field('Измеряемый исход',<select aria-label="Показатель дизайна" value={s.outcome} onChange={(e:any)=>this.setState({outcome:e.target.value,preview:null})}><option value="">Выберите показатель</option>{numeric.map((c:any)=><option key={c.name} value={c.name}>{c.name}{c.identifier_warning?' ⚠ код/ID':''}</option>)}</select>)}
      {field('Группирующий фактор / условие',<select aria-label="Фактор дизайна" value={s.condition} onChange={(e:any)=>this.changeCondition(e.target.value)}><option value="">Выберите фактор</option>{(meta?.columns||[]).filter((c:any)=>c.distinct_values>=2&&c.distinct_values<=20).map((c:any)=><option key={c.name} value={c.name}>{c.name}</option>)}</select>)}
      {field('Условие A (опорное)',<select aria-label="Уровень A" value={s.level_a} onChange={(e:any)=>this.setState({level_a:e.target.value,preview:null})}><option value="">Выберите</option>{(condition?.levels||[]).map((v:string)=><option key={v} value={v}>{v}</option>)}</select>)}
      {field('Условие B (сравниваемое)',<select aria-label="Уровень B" value={s.level_b} onChange={(e:any)=>this.setState({level_b:e.target.value,preview:null})}><option value="">Выберите</option>{(condition?.levels||[]).map((v:string)=><option key={v} value={v}>{v}</option>)}</select>)}
      {field('Идентификатор пациента',<select aria-label="Ключ пациента" value={s.subject} onChange={(e:any)=>this.setState({subject:e.target.value,preview:null})}><option value="">Не выбран (только независимые группы)</option>{(meta?.columns||[]).map((c:any)=><option key={c.name} value={c.name}>{c.name}</option>)}</select>,'Для зависимых наблюдений обязателен. В независимых группах позволяет обнаружить повторную запись пациента.')}
      {field('Уровень α',<select aria-label="Уровень значимости" value={s.alpha} onChange={(e:any)=>this.setState({alpha:e.target.value,preview:null})}><option value="0.01">0,01</option><option value="0.05">0,05</option><option value="0.1">0,10</option></select>)}
      {field('Гипотеза (необязательно)',<select aria-label="Гипотеза дизайна" value={s.hypothesis_id} onChange={(e:any)=>this.setState({hypothesis_id:e.target.value,preview:null})}><option value="">Без привязки</option>{s.hypotheses.map((h:any)=><option key={h.id} value={h.id}>{h.spec.code} · {h.spec.statement}</option>)}</select>)}
     </div>
     {field('Методологическое обоснование',<textarea rows={2} aria-label="Обоснование дизайна" value={s.rationale} placeholder="Почему именно эта модель? Как обеспечена независимость или парность?" onChange={(e:any)=>this.setState({rationale:e.target.value,preview:null})}/>)}
     <div className="form-actions"><button className="btn secondary" disabled={s.busy||!s.programId||!meta} onClick={()=>this.inspect()}>Проверить применимость</button><button className="btn primary" disabled={s.busy||!s.preview||s.preview.assessment.status!=='ready'} onClick={()=>this.create()}>Сохранить проверенный план</button></div>
    </section>
    <section className="panel stat-design-diagnostic"><header className="panel-head"><div><h3>Аудит дизайна</h3><p>Проверка структуры до статистического расчёта</p></div></header>
      {!s.preview?<div className="panel-empty"><I n="shield" size={28}/><p>Задайте роли переменных и нажмите «Проверить применимость».</p><p>Ни один тест не запускается автоматически.</p></div>:
      <div className="stat-design-assessment">
       {chip(s.preview.assessment.status==='ready'?'Можно сохранить план':'Расчёт заблокирован',s.preview.assessment.status==='ready'?'teal':'warning')}
       <h3>{s.preview.assessment.method==='welch_t'?'Критерий Уэлча':'Парный t-критерий'}</h3>
       <p>Оцениваемое различие: {s.preview.assessment.estimand}</p>
       <div className="stat-design-metrics"><div><strong>{s.preview.assessment.n_a}</strong><small>Условие A</small></div><div><strong>{s.preview.assessment.n_b}</strong><small>Условие B</small></div><div><strong>{s.preview.assessment.n_pairs??'—'}</strong><small>Полные пары</small></div></div>
       <p className="text-note">Исключено из-за исхода: {s.preview.assessment.n_invalid_outcome}; другие условия: {s.preview.assessment.n_excluded_other_conditions}</p>
       {s.preview.assessment.problems.map((v:string,i:number)=><div className="stat-issue critical" key={'p'+i}><I n="alert" size={16}/>{v}</div>)}
       {s.preview.assessment.warnings.map((v:string,i:number)=><div className="stat-issue" key={'w'+i}><I n="alert" size={16}/>{v}</div>)}
       <div className="note-strip"><I n="shield"/><span>Диагностика не доказывает причинность, эквивалентность, нормальность или отсутствие смещения.</span></div>
      </div>}
    </section>
   </div>
   <section className="panel"><header className="panel-head"><div><h3>Зарегистрированные планы и результаты</h3><p>Ревизии сохраняются; при изменении таблицы расчёт отмечается как устаревший</p></div></header>
    {!s.plans.length?<div className="panel-empty">Пока нет сохранённых планов</div>:<div className="stat-plan-list">{s.plans.map((p:any)=><div className="stat-plan" key={p.id}><div><strong>{p.spec.title}</strong><small>{p.spec.design==='paired'?'Парный':'Независимые'} · {p.spec.outcome} · v{p.spec.dataset_version} · план r{p.revision}</small>{p.stale?<div className="stat-issue"><I n="alert" size={14}/> Источник изменён: текущая версия {p.current_dataset_version}</div>:null}</div><div className="stat-plan-actions">{chip(p.stale?'Требует проверки':'Актуален',p.stale?'warning':'teal')}<button className="btn subtle" onClick={()=>this.loadRuns(p.id)}>Результаты</button>{p.stale?<button className="btn secondary" disabled={s.busy} onClick={()=>this.reviseSource(p)}>Пересмотреть v{p.current_dataset_version}</button>:<button className="btn primary" disabled={s.busy} onClick={()=>this.execute(p)}>Запустить</button>}</div></div>)}</div>}
    {s.rebaseReview?<div className="stat-rebase-review"><h3>Проверка новой версии источника</h3><p>План: {s.rebaseReview.plan.spec.title} · источник v{s.rebaseReview.preview.spec.dataset_version}. Изменение ревизии не меняет и не удаляет старые расчёты.</p>
      {chip(s.rebaseReview.preview.assessment.status==='ready'?'Структура подходит':'Требуется исправление данных',s.rebaseReview.preview.assessment.status==='ready'?'teal':'warning')}
      {s.rebaseReview.preview.assessment.problems.map((x:string,i:number)=><div className="stat-issue critical" key={i}>{x}</div>)}
      {s.rebaseReview.preview.assessment.warnings.map((x:string,i:number)=><div className="stat-issue" key={i}>{x}</div>)}
      <div className="form-actions"><button className="btn subtle" onClick={()=>this.setState({rebaseReview:null})}>Отмена</button><button className="btn primary" disabled={s.busy||s.rebaseReview.preview.assessment.status!=='ready'} onClick={()=>this.approveRebase()}>Подтвердить новую ревизию</button></div>
    </div>:null}
    {selected?<div className="stat-runs"><h3>История вычислений: {selected.spec.title}</h3>{!s.runs.length?<p className="text-note">Расчётов ещё нет</p>:s.runs.map((r:any)=><div className="stat-result" key={r.id}><div className="row-between"><strong>Запуск {r.created_at?.slice(0,16)} · ревизия {r.plan_revision}</strong>{chip(r.stale?'Устаревший результат':'Актуален',r.stale?'warning':'teal')}</div><div className="stat-design-metrics"><div><strong>{fmt(r.result.result.difference_b_minus_a)}</strong><small>Разность B − A</small></div><div><strong>{pFmt(r.result.result.p_value)}</strong><small>p (двустороннее)</small></div><div><strong>{fmt(r.result.result.effect_size)}</strong><small>{r.result.result.effect_size_name}</small></div></div><p>ДИ {Math.round(r.result.result.confidence_level*100)}%: [{fmt(r.result.result.ci_low)}; {fmt(r.result.result.ci_high)}]</p><p className="text-note">{r.result.result.interpretation_guard}</p></div>)}</div>:null}
   </section></div>}
  </div>;
 }
}

/* Research Core 2.1: project-level scientific protocols and provenance graph.
   This panel uses the real API and never simulates statistical execution. */
class ResearchCoreView extends React.Component<{projectId:string;datasets:Dataset[]},any>{
 constructor(props:{projectId:string;datasets:Dataset[]}){super(props);this.state={
  programs:[],detail:null,selected:'',busy:false,error:'',notice:'',tab:'protocol',newName:'',newQuestion:'',
  name:'',question:'',objective:'',design:'observational',protocol:{population:'',inclusion:'',exclusion:'',outcomes:'',methods:'',limitations:'',notes:''},
  hcode:'H1',hstatement:'',houtcome:'',hrule:'',hnotes:'',
  dataId:'',kind:'dataset',refId:'',role:'source',hypothesisId:'',label:'',artifacts:[],
  manifestTitle:'Контрольная версия протокола',history:[],manifestView:null,
 };}
 componentDidMount(){this.reload();}
 componentDidUpdate(old:{projectId:string;datasets:Dataset[]}){if(old.projectId!==this.props.projectId){this.setState({selected:'',detail:null},()=>this.reload());}}
 base(){return u(this.props.projectId,undefined,'/research');}
 async perform(task:()=>Promise<any>,success=''){this.setState({busy:true,error:'',notice:''});try{const res=await task();this.setState({busy:false,notice:success});return res;}catch(e:any){this.setState({busy:false,error:e.message||String(e)});return null;}}
 async reload(id?:string){const programs=await this.perform(()=>api(this.base()));if(!programs)return;
  const selected=id||this.state.selected||programs.programs[0]?.id||'';
  this.setState({programs:programs.programs,selected});
  if(selected&&programs.programs.some((p:any)=>p.id===selected))await this.load(selected);
  else this.setState({detail:null});
 }
 async load(id:string){const detail=await this.perform(()=>api(this.base()+'/'+id));if(!detail)return;
  const p=detail.program;
  this.setState({selected:id,detail,name:p.name,question:p.question,objective:p.objective,design:p.design,protocol:p.protocol,manifestView:null});
 }
 async create(){const name=this.state.newName,question=this.state.newQuestion;
  if(!name.trim()||!question.trim()){this.setState({error:'Укажите название исследования и научный вопрос'});return;}
  const r=await this.perform(()=>api(this.base(),'POST',{name,question,objective:'',design:'observational',protocol:{}}),'Исследование создано');
  if(r){this.setState({newName:'',newQuestion:''});await this.reload(r.program.id);}
 }
 async saveProtocol(){const {selected,detail,name,question,objective,design,protocol}=this.state;
  const result=await this.perform(()=>api(this.base()+'/'+selected+'/protocol','PUT',{
   expected_revision:detail.program.revision,spec:{name,question,objective,design,protocol}}),'Новая ревизия протокола сохранена');
  if(result){await this.reload(selected);}
 }
 async addHypothesis(){const s=this.state;
  const result=await this.perform(()=>api(this.base()+'/'+s.selected+'/hypotheses','POST',{
   code:s.hcode,statement:s.hstatement,primary_outcome:s.houtcome,decision_rule:s.hrule,notes:s.hnotes,state:'planned'
  }),'Гипотеза сохранена');
  if(result){this.setState({hcode:'H'+(s.detail.hypotheses.length+2),hstatement:'',houtcome:'',hrule:'',hnotes:''});await this.reload(s.selected);}
 }
 async changeHypothesis(h:any,state:string){const result=await this.perform(()=>api(this.base()+'/'+this.state.selected+'/hypotheses/'+h.id,'PUT',{
  expected_revision:h.revision,spec:{...h.spec,state}}),'Этап гипотезы изменён');
  if(result)await this.reload(this.state.selected);
 }
 async changeData(id:string,kind:string='dataset'){
  this.setState({dataId:id,kind,refId:kind==='dataset'?id:'',artifacts:[]});
  if(!id||kind==='dataset')return;
  const paths:{[key:string]:string}={group:'groups',report:'reports',paired:'paired',repeated:'repeated'};
  const r=await this.perform(()=>api(u(this.props.projectId,id)+'/'+paths[kind]));
  if(!r)return;
  const values=(r.groups||r.reports||r.runs||[]).filter((x:any)=>!x.stale);
  this.setState({artifacts:values,refId:values[0]?.id||''});
 }
 async addEvidence(){const s=this.state;
  const result=await this.perform(()=>api(this.base()+'/'+s.selected+'/evidence','POST',{
   dataset_id:s.dataId,kind:s.kind,ref_id:s.kind==='dataset'?s.dataId:s.refId,
   hypothesis_id:s.hypothesisId||null,role:s.role,label:s.label
  }),'Материал добавлен с фиксацией версии данных');
  if(result){this.setState({label:''});await this.reload(s.selected);}
 }
 async removeEvidence(id:string){const result=await this.perform(()=>api(this.base()+'/'+this.state.selected+'/evidence/'+id,'DELETE'),'Связь удалена');
  if(result)await this.reload(this.state.selected);
 }
 async freeze(){const result=await this.perform(()=>api(this.base()+'/'+this.state.selected+'/manifests','POST',{title:this.state.manifestTitle}),'Неизменяемый паспорт плана создан');
  if(result)await this.reload(this.state.selected);
 }
 async viewManifest(id:string){const result=await this.perform(()=>api(this.base()+'/'+this.state.selected+'/manifests/'+id));if(result)this.setState({manifestView:result});}
 async loadHistory(){const result=await this.perform(()=>api(this.base()+'/'+this.state.selected+'/history'));if(result)this.setState({history:result.revisions});}
 selectTab(tab:string){this.setState({tab});if(tab==='history')this.loadHistory();}
 input(label:string,value:string,change:(value:string)=>void,long=false,placeholder=''){
  return <label className="field"><span>{label}</span>{long?<textarea rows={3} value={value} placeholder={placeholder} onChange={(e:any)=>change(e.target.value)}/>:<input value={value} placeholder={placeholder} onChange={(e:any)=>change(e.target.value)}/>}</label>;
 }
 render(){const s=this.state;const d=s.detail,p=d?.program;
  const inputEvidence=(d?.evidence||[]).filter((e:any)=>e.role==='source'||e.role==='cohort');
  const resultEvidence=(d?.evidence||[]).filter((e:any)=>e.role!=='source'&&e.role!=='cohort');
  return <div className="research-core">
   {s.error?<div className="toast error" role="alert"><I n="alert"/><span>{s.error}</span><button onClick={()=>this.setState({error:''})}>×</button></div>:null}
   {s.notice?<div className="toast success"><I n="check"/><span>{s.notice}</span></div>:null}
   <div className="research-hero"><div><span className="eyebrow">RESEARCH CORE · 2.1</span><h2>Исследовательские программы</h2><p>Протокол → гипотезы → подтверждённые источники → фиксированные версии научного плана.</p></div><div className="research-hero-tag"><I n="shield" size={17}/> Проверяемые зависимости</div></div>
   <div className="research-layout"><section className="panel research-list">
    <header className="panel-head"><div><h3>Мои исследования</h3><p>{s.programs.length} в проекте</p></div></header>
    {s.programs.map((r:any)=><button className={'research-study-link '+(s.selected===r.id?'active':'')} onClick={()=>this.load(r.id)} key={r.id}><I n="studies" size={18}/><span><strong>{r.name}</strong><small>{r.design} · ревизия {r.revision}</small></span><I n="chevron" size={14}/></button>)}
    <div className="research-create"><strong>Новое исследование</strong>
    {this.input('Название',s.newName,(v)=>this.setState({newName:v}),false,'Пилотное исследование')}
    {this.input('Научный вопрос',s.newQuestion,(v)=>this.setState({newQuestion:v}),true,'Что именно мы хотим установить?')}
    <button className="btn primary" disabled={s.busy||!s.newName.trim()||!s.newQuestion.trim()} onClick={()=>this.create()}><I n="plus" size={15}/> Создать исследование</button>
    </div>
   </section>
   <div className="research-main">
    {!p?<div className="empty-card"><I n="studies" size={34}/><h2>От научного вопроса к доказательствам</h2><p>Создайте первое исследование. В отличие от обычной карточки это отдельный версионируемый объект, объединяющий несколько таблиц, гипотез и результатов.</p></div>:<div className="research-program-content">
    <div className="research-summary"><div><span className="eyebrow">ПРОТОКОЛ · РЕВИЗИЯ {p.revision}</span><h2>{p.name}</h2><p>{p.question}</p></div><div>{(d.stale_evidence||d.stale_workflows)?chip('Связи требуют проверки: '+(d.stale_evidence+(d.stale_workflows||0)),'warning'):chip('Источники актуальны','teal')}</div></div>
    <div className="research-metrics"><div><strong>{d.hypotheses.length}</strong><small>Гипотез</small></div><div><strong>{d.evidence.length}</strong><small>Привязанных материалов</small></div><div><strong>{d.manifests.length}</strong><small>Снимков плана</small></div></div>
    <div className="research-tabs" role="tablist">{[['protocol','Протокол'],['hypotheses','Гипотезы'],['evidence','Материалы'],['graph','Карта исследования'],['history','История']].map(([key,label])=><button key={key} role="tab" aria-selected={s.tab===key} className={s.tab===key?'active':''} onClick={()=>this.selectTab(key)}>{label}</button>)}</div>
    {s.tab==='protocol'?<section className="panel"><header className="panel-head"><div><h3>Протокол исследования</h3><p>Содержание и методология сохраняются по ревизиям, без удаления предыдущих версий</p></div>{chip('v'+p.revision)}</header>
     <div className="form-grid two">
      {this.input('Название',s.name,(v)=>this.setState({name:v}))}
      <label className="field"><span>Дизайн исследования</span><select value={s.design} onChange={(e:any)=>this.setState({design:e.target.value})}>{[['observational','Наблюдательное'],['experimental','Экспериментальное'],['longitudinal','Продольное'],['cross_sectional','Поперечное'],['exploratory','Разведочное']].map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
     </div>{this.input('Научный вопрос',s.question,(v)=>this.setState({question:v}),true)}{this.input('Цель',s.objective,(v)=>this.setState({objective:v}),true)}
     {([['population','Популяция и единица наблюдения'],['inclusion','Критерии включения'],['exclusion','Критерии исключения'],['outcomes','Первичные и вторичные показатели'],['methods','План анализа / статистические методы'],['limitations','Ограничения и смещения'],['notes','Примечания']] as string[][]).map(([key,label])=><div key={key}>{this.input(label,s.protocol[key]||'',v=>this.setState({protocol:{...s.protocol,[key]:v}}),true)}</div>)}
     <div className="form-actions"><button className="btn primary" disabled={s.busy} onClick={()=>this.saveProtocol()}>Сохранить новую ревизию</button></div>
    </section>:null}
    {s.tab==='hypotheses'?<div className="research-stack"><section className="panel"><header className="panel-head"><div><h3>Зарегистрировать гипотезу</h3><p>Зафиксируйте вопрос и правило интерпретации до запуска анализа</p></div></header>
     <div className="form-grid two">{this.input('Код (H1, H2...)',s.hcode,v=>this.setState({hcode:v}))}{this.input('Первичный показатель',s.houtcome,v=>this.setState({houtcome:v}))}</div>
     {this.input('Проверяемое утверждение',s.hstatement,v=>this.setState({hstatement:v}),true)}{this.input('Правило интерпретации',s.hrule,v=>this.setState({hrule:v}),true)}
     <button className="btn primary" disabled={s.busy||!s.hstatement.trim()} onClick={()=>this.addHypothesis()}>Добавить гипотезу</button>
    </section><section className="panel"><header className="panel-head"><div><h3>Гипотезы программы</h3><p>Этап меняется отдельно от версии исходных данных</p></div></header>
     {d.hypotheses.length?d.hypotheses.map((h:any)=><div className="research-hypothesis" key={h.id}><div><strong>{h.spec.code} · {h.spec.statement}</strong><small>Показатель: {h.spec.primary_outcome||'не указан'} · ревизия {h.revision}</small><p>{h.spec.decision_rule||'Правило интерпретации не задано'}</p></div><select aria-label={'Этап '+h.spec.code} value={h.spec.state} onChange={(e:any)=>{const value=e.target.value;this.changeHypothesis(h,value)}}><option value="planned">Запланирована</option><option value="in_progress">Анализируется</option><option value="review">Проверяется</option><option value="completed">Завершена</option></select></div>):<div className="panel-empty">Гипотез пока нет</div>}
    </section></div>:null}
    {s.tab==='evidence'?<div className="research-stack"><section className="panel"><header className="panel-head"><div><h3>Привязать материал</h3><p>Ссылки фиксируют источник и версию данных; старые результаты не считаются актуальными</p></div></header>
     <div className="form-grid two"><label className="field"><span>Исходная таблица</span><select value={s.dataId} onChange={(e:any)=>this.changeData(e.target.value,s.kind)}><option value="">Выберите таблицу</option>{this.props.datasets.map(x=><option key={x.id} value={x.id}>{x.name} · v{x.current_version}</option>)}</select></label>
     <label className="field"><span>Тип материала</span><select value={s.kind} onChange={(e:any)=>this.changeData(s.dataId,e.target.value)}><option value="dataset">Набор данных</option><option value="group">Выборка / группа</option><option value="report">Статистический отчёт</option><option value="paired">Парный анализ</option><option value="repeated">Анализ визитов 3+</option></select></label>
     {s.kind!=='dataset'?<label className="field"><span>Сохранённый объект</span><select value={s.refId} onChange={(e:any)=>this.setState({refId:e.target.value})}><option value="">Выберите объект</option>{s.artifacts.map((r:any)=><option key={r.id} value={r.id}>{r.spec?.name||r.title||r.plan?.outcome||r.id.slice(0,8)}</option>)}</select></label>:null}
     <label className="field"><span>Связать с гипотезой</span><select value={s.hypothesisId} onChange={(e:any)=>this.setState({hypothesisId:e.target.value})}><option value="">Исследование в целом</option>{d.hypotheses.map((h:any)=><option key={h.id} value={h.id}>{h.spec.code}</option>)}</select></label>
     <label className="field"><span>Роль материала</span><select value={s.role} onChange={(e:any)=>this.setState({role:e.target.value})}><option value="source">Исходный источник</option><option value="cohort">Выборка</option><option value="primary_result">Основной результат</option><option value="secondary_result">Дополнительный результат</option><option value="supporting">Подтверждающий материал</option></select></label>
     {this.input('Описание',s.label,v=>this.setState({label:v}),false,'Например, исходная стабилометрия')}
     </div><button className="btn primary" disabled={s.busy||!s.dataId||(s.kind!=='dataset'&&!s.refId)} onClick={()=>this.addEvidence()}>Добавить связь</button>
    </section><section className="panel"><header className="panel-head"><div><h3>Библиотека доказательств и материалов</h3><p>{d.evidence.length} ссылок, {d.stale_evidence} требуют пересмотра</p></div></header>
     {d.evidence.length?d.evidence.map((e:any)=><div className="research-evidence" key={e.id}><div className="research-evidence-icon"><I n={e.kind==='dataset'?'data':e.kind==='group'?'groups':'reports'} size={18}/></div><div><strong>{e.label||({dataset:'Набор данных',group:'Группа',report:'Отчёт',paired:'Парный анализ',repeated:'Анализ повторных визитов'} as any)[e.kind]}</strong><small>{e.kind} · версия {e.source_version} · {e.role}{e.hypothesis_id?' · гипотеза':''}</small>{e.stale?<p className="research-warning">{e.reason}</p>:null}</div>{e.stale?chip('Устарел','warning'):chip('Актуален','teal')}<button className="icon-btn" title="Удалить связь" onClick={()=>this.removeEvidence(e.id)}><I n="close" size={15}/></button></div>):<div className="panel-empty">Прикрепите источник или результат — связь будет отслеживаться при изменении данных</div>}
    </section></div>:null}
    {s.tab==='graph'?<div className="research-stack"><section className="panel"><header className="panel-head"><div><h3>Карта зависимостей исследования</h3><p>Рабочее представление связей, не исполняемый конструктор Workflow</p></div></header>
     <div className="research-graph">
       <div className="research-graph-node protocol"><small>ПЛАН · v{p.revision}</small><strong>{p.name}</strong></div>
       <div className="research-graph-connector"/>
       <div className="research-graph-row">{inputEvidence.length?inputEvidence.map((e:any)=><div className={'research-graph-node '+(e.stale?'stale':'source')} key={e.id}><small>{e.kind} · источник v{e.source_version}</small><strong>{e.label||e.ref_id.slice(0,8)}</strong>{e.stale?<em>{e.reason}</em>:null}</div>):<div className="research-graph-node placeholder">Данные и выборки пока не связаны</div>}</div>
       <div className="research-graph-connector"/>
       <div className="research-graph-row">{d.hypotheses.length?d.hypotheses.map((h:any)=><div className="research-graph-node hypothesis" key={h.id}><small>{h.spec.code} · ревизия {h.revision}</small><strong>{h.spec.statement}</strong></div>):<div className="research-graph-node placeholder">Добавьте гипотезы</div>}</div>
       <div className="research-graph-connector"/>
       <div className="research-graph-row">{d.design_plans?.length?d.design_plans.map((p:any)=><div className={'research-graph-node '+(p.stale?'stale':'source')} key={p.id}><small>СТАТИСТИЧЕСКИЙ ПЛАН · r{p.revision} · источник v{p.source_version}</small><strong>{p.title}</strong><em>{p.method}{p.stale?' · требует проверки':''}</em></div>):<div className="research-graph-node placeholder">Статистических планов пока нет</div>}</div>
       {d.workflows?.length?<div className="research-workflow-branch"><div className="research-graph-connector"/><div className="research-graph-row">{d.workflows.map((w:any)=><div className={'research-graph-node '+(w.stale?'stale':'source')} key={w.id}><small>WORKFLOW · ревизия {w.revision}</small><strong>{w.name}</strong><em>{w.sources.length} источников{w.stale?' · требуется пересмотр':''}</em></div>)}</div></div>:null}
       <div className="research-graph-connector"/>
       <div className="research-graph-row">{resultEvidence.length?resultEvidence.map((e:any)=><div className={'research-graph-node '+(e.stale?'stale':'source')} key={e.id}><small>{e.kind} · результат v{e.source_version}</small><strong>{e.label||e.ref_id.slice(0,8)}</strong>{e.stale?<em>{e.reason}</em>:null}</div>):<div className="research-graph-node placeholder">Сохранённые результаты ещё не прикреплены</div>}</div>
     </div>
     <div className="note-strip"><I n="shield"/><span>Карта показывает происхождение данных и изменения протокола. Она пока не выполняет статистические сценарии автоматически.</span></div>
    </section></div>:null}
    {s.tab==='history'?<div className="research-stack"><section className="panel"><header className="panel-head"><div><h3>Фиксация научного плана</h3><p>Создать неизменяемый паспорт методологии и материалов для воспроизводимости</p></div></header>
     {this.input('Название контрольной версии',s.manifestTitle,v=>this.setState({manifestTitle:v}))}<button className="btn primary" disabled={s.busy||d.stale_evidence>0||(d.stale_workflows||0)>0} onClick={()=>this.freeze()}>Зафиксировать паспорт плана</button>
     {(d.stale_evidence>0||(d.stale_workflows||0)>0||d.design_plans?.some((x:any)=>x.stale))?<p className="research-warning">Перед фиксацией необходимо проверить устаревшие ссылки.</p>:null}<p className="text-note">Фиксация не запускает анализ и не доказывает гипотезу; она хранит версию научного плана и происхождение материалов.</p>
    </section><section className="panel"><header className="panel-head"><div><h3>Контрольные версии</h3><p>Предыдущие версии остаются доступными после редактирования</p></div></header>
    {d.manifests.map((m:any)=><div className="research-evidence" key={m.id}><I n="history" size={19}/><div><strong>{m.title}</strong><small>{m.created_at?.slice(0,16)}</small></div>{m.stale?chip('Изменён','warning'):chip('Совпадает','teal')}<button className="btn subtle" onClick={()=>this.viewManifest(m.id)}>Открыть</button></div>)}
    {s.manifestView?<pre className="json-panel" aria-label="Сохранённый паспорт плана">{JSON.stringify(s.manifestView,null,2)}</pre>:null}
    </section><section className="panel"><header className="panel-head"><div><h3>История редакций протокола</h3></div></header>{s.history.map((h:any)=><div className="library-row" key={h.revision}><div><strong>Ревизия {h.revision}</strong><small>{h.saved_at}</small></div>{chip('Сохранена')}</div>)}</section></div>:null}
   </div>}
   </div></div>
  </div>;
 }
}

/* Data Intelligence 2.3: human-confirmed semantic schema and safe derived variables. */
class DataIntelligenceView extends React.Component<{projectId:string;datasets:Dataset[];datasetId:string;onCommitted:()=>Promise<void>},any>{
 constructor(props:any){super(props);this.state={datasetId:props.datasetId||props.datasets[0]?.id||'',doc:null,column:'',role:'other',label:'',unit:'',description:'',formula:'',target:'',preview:null,history:[],busy:false,error:'',notice:''};}
 componentDidMount(){this.load();}
 componentDidUpdate(prev:any){if(prev.datasetId!==this.props.datasetId&&this.props.datasetId!==this.state.datasetId)this.setState({datasetId:this.props.datasetId,doc:null,preview:null},()=>this.load());}
 base(){return u(this.props.projectId,this.state.datasetId);}
 async run(fn:()=>Promise<any>,success:string=''){this.setState({busy:true,error:'',notice:''});try{const result=await fn();this.setState({busy:false,notice:success});return result;}catch(e:any){this.setState({busy:false,error:e.message||String(e)});return null;}}
 async load(){if(!this.state.datasetId)return;try{const [doc,history]=await Promise.all([api(this.base()+'/dictionary'),api(this.base()+'/dictionary/history')]);const chosen=doc.profile.some((c:any)=>c.name===this.state.column)?this.state.column:doc.profile[0]?.name||'';this.setState({doc,history:history.revisions,column:chosen,...this.entryFor(doc,chosen)});}catch(e:any){this.setState({error:e.message});}}
 entryFor(doc:any,column:string){const profile=doc?.profile.find((c:any)=>c.name===column);const entry=doc?.fields[column]||{};return {role:entry.role||profile?.suggested_role||'other',label:entry.label||'',unit:entry.unit||'',description:entry.description||''};}
 async save(){const s=this.state;if(!s.doc||!s.column)return;const r=await this.run(()=>api(this.base()+'/dictionary','PUT',{expected_revision:s.doc.revision,source_version:s.doc.version,column:s.column,entry:{role:s.role,label:s.label,unit:s.unit,description:s.description}}),'Паспорт переменной сохранён');if(r){this.setState({doc:r,...this.entryFor(r,s.column)});const h=await api(this.base()+'/dictionary/history');this.setState({history:h.revisions});}}
 async previewFormula(){const s=this.state;const r=await this.run(()=>api(this.base()+'/derived/preview','POST',{formula:s.formula,target:s.target}));if(r)this.setState({preview:r});}
 async applyFormula(){const s=this.state;if(!s.preview||!s.doc)return;
  if(!window.confirm('Создать новый столбец и сохранить новую версию таблицы?'))return;
  const r=await this.run(()=>api(this.base()+'/derived/apply','POST',{formula:s.formula,target:s.target,version:s.preview.version,token:s.preview.token,confirm:true}),'Показатель создан и сохранён в истории');
  if(r){this.setState({preview:null,formula:'',target:''});await this.props.onCommitted();await this.load();}
 }
 render(){const s=this.state,d=s.doc;return <div>
  <div className="dataset-toolbar"><div><strong>Словарь данных</strong><small>Паспорт переменных и воспроизводимые вычисления</small></div><select aria-label="Таблица для словаря" value={s.datasetId} onChange={(e:any)=>{const id=e.target.value;this.setState({datasetId:id,doc:null,column:'',preview:null},()=>this.load());}}>{this.props.datasets.map(x=><option key={x.id} value={x.id}>{x.name} · v{x.current_version}</option>)}</select></div>
  {s.error?<div className="toast error" role="alert">{s.error}</div>:null}{s.notice?<div className="toast success">{s.notice}</div>:null}
  {d?<div><div className="metrics compact"><div className="metric"><span>Переменных</span><strong>{d.profile.length}</strong></div><div className="metric"><span>Описано</span><strong>{Object.keys(d.fields).length}</strong></div><div className="metric"><span>Строк</span><strong>{d.profile[0]?.n||0}</strong></div><div className="metric"><span>Ревизия словаря</span><strong>{d.revision}</strong></div></div>
   <div className="two-cols quality-cols"><section className="panel"><header className="panel-head"><div><h3>Паспорт переменной</h3><p>Рекомендации по типу не подменяют решение исследователя</p></div></header>
    {field('Переменная',<select aria-label="Переменная словаря" value={s.column} onChange={(e:any)=>{const c=e.target.value;this.setState({column:c,...this.entryFor(d,c)});}}>{d.profile.map((c:any)=><option key={c.name} value={c.name}>{c.name}</option>)}</select>)}
    {field('Научная роль',<select aria-label="Роль переменной" value={s.role} onChange={(e:any)=>this.setState({role:e.target.value})}><option value="identifier">Идентификатор</option><option value="outcome">Измеряемый показатель</option><option value="factor">Группирующий фактор</option><option value="covariate">Ковариата</option><option value="time">Время / визит</option><option value="text">Текст / комментарий</option><option value="other">Другая</option></select>)}
    {field('Понятное название',<input aria-label="Название переменной" maxLength={160} value={s.label} onChange={(e:any)=>this.setState({label:e.target.value})}/>)}
    {field('Единица измерения',<input aria-label="Единица измерения" maxLength={40} value={s.unit} placeholder="мм, мм², лет…" onChange={(e:any)=>this.setState({unit:e.target.value})}/>)}
    {field('Научное описание',<textarea aria-label="Описание переменной" rows={3} maxLength={600} value={s.description} onChange={(e:any)=>this.setState({description:e.target.value})}/>)}
    <button className="btn primary" disabled={s.busy||!s.column} onClick={()=>this.save()}>Сохранить описание</button>
    {d.needs_review?<div className="note-strip"><I n="alert"/> Требуется пересмотр паспорта: {d.unavailable_fields.concat(d.dtype_changed_fields||[]).join(', ')}</div>:null}
   </section><section className="panel"><header className="panel-head"><div><h3>Профиль и качество</h3><p>Проверка выбранной переменной</p></div></header>
     {(()=>{const p=d.profile.find((x:any)=>x.name===s.column);return p?<div><div className="info-pair"><span>Формат хранения</span><strong>{p.dtype}</strong></div><div className="info-pair"><span>Заполнено / всего</span><strong>{p.n-p.missing} / {p.n}</strong></div><div className="info-pair"><span>Уникальных значений</span><strong>{p.unique}</strong></div><div className="info-pair"><span>Среднее</span><strong>{fmt(p.mean)}</strong></div><div className="info-pair"><span>Минимум / максимум</span><strong>{fmt(p.minimum)} / {fmt(p.maximum)}</strong></div>{p.identifier_warning?<div className="note-strip"><I n="alert"/> Возможный идентификатор: не анализируйте его как числовой показатель.</div>:null}</div>:null;})()}
   </section></div>
   {s.history.length?card('История паспорта переменных',<div className="history-timeline">{s.history.slice(0,8).map((h:any)=><div className="history-item" key={h.revision}><div className="history-point"/><div><strong>Ревизия {h.revision}</strong><p>Источник: версия {h.source_version} · {h.updated_at} · описано полей: {Object.keys(h.fields).length}</p></div></div>)}</div>,'Старые описания остаются в SQLite и в резервных копиях; история не переписывается'):null}
   {card('Конструктор производного показателя',<div><p className="text-note">Используйте точное имя столбца: <code>col("S_closed") - col("S_open")</code>. Допустимы +, −, ×, /, степень 0–4, abs(), sqrt(), log(). Произвольный код не выполняется.</p>
    <div className="form-grid">{field('Название нового столбца',<input aria-label="Новый показатель" value={s.target} onChange={(e:any)=>this.setState({target:e.target.value,preview:null})} placeholder="delta_S"/>)}
    {field('Формула',<textarea aria-label="Формула показателя" rows={2} maxLength={350} value={s.formula} onChange={(e:any)=>this.setState({formula:e.target.value,preview:null})} placeholder={'col("S_closed") - col("S_open")'}/>)}</div>
    <div className="form-actions"><button className="btn secondary" disabled={s.busy||!s.target||!s.formula} onClick={()=>this.previewFormula()}>Проверить формулу</button>{s.preview?<button className="btn primary" disabled={s.busy} onClick={()=>this.applyFormula()}>Создать столбец · новая версия</button>:null}</div>
    {s.preview?<div className="preview-box"><strong>Предпросмотр: {s.preview.target}</strong><div className="result-strip">Корректных результатов: {s.preview.valid_result} · пропущенных/нечисловых: {s.preview.missing_result}</div><div className="mini-row-list">{s.preview.sample.map((x:any)=><span key={x.row}>{x.row}: {fmt(x.value)}</span>)}</div></div>:null}</div>,'Отрицательный корень, деление на ноль и другие неопределённые значения превращаются в пропуски с предупреждением.')}
  </div>:<div className="panel-empty">Выберите таблицу, чтобы открыть паспорт переменных.</div>}
 </div>}
}

/* Universal visual execution studio. Node positions and edges are editable without external dependencies. */
const WF_KINDS:any={source:'Источник',select:'Выбрать поля',filter:'Фильтр строк',drop_missing:'Удалить пропуски',derive:'Вычислить показатель',merge:'Объединить 1:1',describe:'Описательная статистика',welch:'Критерий Уэлча',paired:'Парный t-критерий',correlation:'Корреляция',chart:'График'};
const WF_ARITY:any={source:0,select:1,filter:1,drop_missing:1,derive:1,merge:2,describe:1,welch:1,paired:1,correlation:1,chart:1};
const WF_CONFIG:any={source:{},select:{columns:[]},filter:{column:'',operator:'eq',value:''},drop_missing:{columns:[],mode:'any',include_blank:true},derive:{target:'',formula:''},merge:{left_key:'',right_key:'',how:'inner'},describe:{columns:[]},welch:{condition:'',outcome:'',level_a:'',level_b:'',subject:'',alpha:0.05},paired:{condition:'',outcome:'',level_a:'',level_b:'',subject:'',alpha:0.05},correlation:{x:'',y:'',subject:'',method:'pearson'},chart:{chart_type:'histogram',column:'',group:'',bins:10}};
const wfComma=(value:string)=>value.split(',').map(s=>s.trim()).filter(Boolean);
const wfString=(value:any)=>Array.isArray(value)?value.join(', '):String(value??'');
/* Research Lab 2.6: guided analysis is an accessible entrance to the SAME
 * project-scoped, revision-pinned WorkflowStudio engine as expert mode. */
const QUICK_GOALS:any={
 describe:{title:'Быстрая сводка',subtitle:'Кратко описать один выбранный показатель',icon:'data'},
 correlation:{title:'Проверить связь',subtitle:'Меняются ли два показателя вместе? Это не доказывает причинность',icon:'analysis'},
 welch:{title:'Сравнить две группы',subtitle:'Различаются ли средние двух независимых групп?',icon:'groups'},
 paired:{title:'Сравнить до и после',subtitle:'Измерения одних и тех же участников в разные моменты',icon:'visits'},
 chart:{title:'Построить график',subtitle:'Посмотреть распределение и необычные значения',icon:'analysis'}
};
/** A successful HTTP response is not proof that a calculation can be rendered.
 * Check the data contract before committing it to React state.  In particular
 * the describe node returns an ARRAY, comparisons return an OBJECT and a chart
 * returns a list of numeric bins.  Unexpected shapes must not unmount #root.
 * No values from the source table are included in contract errors. */
function checkedQuickPreview(goal:string, raw:any):any {
 const fail=()=>{throw new Error('Сервер вернул результат в неожиданном формате для выбранного вида анализа. Данные не изменены. Обновите страницу и попробуйте снова; если проблема повторится, сообщите вид анализа и версию программы.');};
 if(!raw||typeof raw!=='object'||!Array.isArray(raw.nodes))return fail();
 const main=raw.nodes.find((n:any)=>n&&n.node_id==='main');
 if(!main||typeof main!=='object'||main.kind!==goal)return fail();
 const isCount=(v:any)=>typeof v==='number'&&Number.isFinite(v)&&v>=0;
 if(!isCount(main.rows)||!isCount(main.columns))return fail();
 if(goal==='describe'){
  if(!Array.isArray(main.statistics)||!main.statistics.every((v:any)=>v&&typeof v==='object'&&typeof v.column==='string'&&isCount(v.n)&&isCount(v.missing)))return fail();
 }else if(goal==='correlation'){
  if(!main.statistics||typeof main.statistics!=='object'||Array.isArray(main.statistics)||!isCount(main.statistics.n))return fail();
  for(const key of ['coefficient','p_value']){const v=main.statistics[key];if(v!==null&&v!==undefined&&(typeof v!=='number'||!Number.isFinite(v)))return fail();}
 }else if(goal==='paired'||goal==='welch'){
  if(!main.statistics||typeof main.statistics!=='object'||!main.statistics.result||typeof main.statistics.result!=='object'||Array.isArray(main.statistics.result))return fail();
  const result=main.statistics.result;
  for(const key of ['difference_b_minus_a','ci_low','ci_high','p_value','effect_size']){const v=result[key];if(v!==null&&v!==undefined&&(typeof v!=='number'||!Number.isFinite(v)))return fail();}
  if(main.statistics.assessment?.warnings&&!Array.isArray(main.statistics.assessment.warnings))return fail();
 }else if(goal==='chart'){
  if(!main.chart||typeof main.chart!=='object'||!Array.isArray(main.chart.items)||
   !main.chart.items.every((v:any)=>v&&typeof v==='object'&&typeof v.label==='string'&&typeof v.value==='number'&&Number.isFinite(v.value)&&v.value>=0))return fail();
 }
 if(raw.comparisons!==null&&raw.comparisons!==undefined){
  if(typeof raw.comparisons!=='object'||(raw.comparisons.groups!==undefined&&!Array.isArray(raw.comparisons.groups)))return fail();
  for(const group of raw.comparisons.groups||[]){if(!group||!Array.isArray(group.scenarios))return fail();}
 }
 return raw;
}

class QuickAnalysisView extends React.Component<{projectId:string;datasets:Dataset[];onData:()=>void;onDescribe:(did:string)=>void;defaultDatasetId:string;onAdvanced:()=>void;onChooseDataset:(did:string)=>void;qualityTools:any;audit:any;versions:any[]},any>{
 private metadataRequestId:number=0;
 private previewRequestId:number=0;
 constructor(props:any){super(props);this.state={datasetId:props.defaultDatasetId||props.datasets[0]?.id||'',meta:null,goal:'describe',outcome:'',second:'',group:'',a:'',b:'',subject:'',method:'pearson',sensitivity:false,preview:null,saved:null,busy:false,error:'',message:'',qualityChecked:false,descriptionResult:null,events:[],detailLevel:'brief',typeDetailsOpen:false,stage:props.datasets.length?'quality':'data'};}
 componentDidMount(){if(this.state.datasetId)this.load(this.state.datasetId);}
 componentDidUpdate(old:any){
   const current=this.props.datasets.find(x=>x.id===this.state.datasetId);
   const prior=old.datasets?.find((x:Dataset)=>x.id===this.state.datasetId);
   const preferred=this.props.datasets[0]?.id||'';
   // Do not setState repeatedly when a project has no datasets: that creates
   // an infinite componentDidUpdate/render loop in React 16.
   if(old.projectId!==this.props.projectId || (old.defaultDatasetId!==this.props.defaultDatasetId && this.props.defaultDatasetId!==this.state.datasetId) || (!current&&this.state.datasetId!==preferred)){
     this.setState({datasetId:this.props.defaultDatasetId||preferred,meta:null,preview:null,saved:null,stage:preferred?'quality':'data'},()=>{if(this.state.datasetId)this.load(this.state.datasetId);});
   } else if(current&&prior&&current.current_version!==prior.current_version)this.load(this.state.datasetId);
 }
 async load(did:string){const request=++this.metadataRequestId;++this.previewRequestId;const pid=this.props.projectId;const sameDataset=did===this.state.datasetId;
  const lastVersion=sameDataset?this.state.meta?.dataset?.current_version:undefined;
  const currentVersion=this.props.datasets.find((d:Dataset)=>d.id===did)?.current_version;
  this.setState((prev:any)=>({datasetId:did,meta:null,preview:null,saved:null,error:'',message:'',qualityChecked:false,
   descriptionResult:null,
   events:sameDataset?(lastVersion&&currentVersion&&lastVersion!==currentVersion?
    [...prev.events,{stage:'Данные',text:'Создана новая версия '+currentVersion+' (после версии '+lastVersion+')',at:new Date().toLocaleString('ru-RU')}]:prev.events):[]}));if(!did)return;
  try{const [data,design]=await Promise.all([api(u(pid,did,'/table')+'?size=30'),api(u(pid,did,'/design/metadata'))]);if(request!==this.metadataRequestId||did!==this.state.datasetId||pid!==this.props.projectId)return;
   const cols:string[]=data.columns||[];
   const numeric:string[]=(design.columns||[]).filter((c:any)=>c.numeric_count>=3&&c.numeric_count===c.nonmissing_count&&!c.identifier_warning&&/int|float|double|decimal/i.test(c.dtype)).map((c:any)=>c.name);
   // Obtain category levels from the FULL dataset, never just the first page.
   // A low-cardinality numeric code (0/1, 1/2/3) can be a grouping factor AND
   // a numeric column. Never hide it from the grouping selector.
   const categoricalColumns:any[]=(design.columns||[]).filter((c:any)=>c.distinct_values>=2&&c.distinct_values<=12&&!c.identifier_warning)
    .sort((a:any,b:any)=>Number(numeric.includes(a.name))-Number(numeric.includes(b.name)));
   const categories:string[]=categoricalColumns.map(c=>c.name);
   const categoryLevels:any={};categoricalColumns.forEach(c=>categoryLevels[c.name]=(c.levels||[]).map((v:any)=>String(v).trim()).filter(Boolean));
   const outcome=numeric[0]||'';const second=numeric.find((c:string)=>c!==outcome)||'';const group=categories[0]||'';
   const subject=cols.find((c:string)=>/(^id$|_id$|code|код|student|station|participant|order)/i.test(c))||'';
   const gValues=categoryLevels[group]||[];
   this.setState({meta:{...data,numeric,categories,categoryLevels},outcome,second,group,subject,a:gValues[0]||'',b:gValues[1]||''});
  }catch(e:any){if(request===this.metadataRequestId&&pid===this.props.projectId)this.setState({error:e.message||String(e)});}}
 categoryValues(group:string):string[]{const m=this.state.meta;if(!m)return [];return m.categoryLevels?.[group]||[];}
 updateGroup(group:string){++this.previewRequestId;const values=this.categoryValues(group);this.setState({group,a:values[0]||'',b:values[1]||'',preview:null,saved:null,busy:false});}
 selected(name:string,value:any){++this.previewRequestId;this.setState({[name]:value,preview:null,saved:null,busy:false,error:'',message:''});}
 workflowSpec(){const s=this.state;const dataset=this.props.datasets.find(d=>d.id===s.datasetId);if(!dataset)throw new Error('Сначала выберите таблицу');
  if(!s.meta)throw new Error('Не удалось прочитать столбцы таблицы');
  const goal=s.goal;const cfg:any=goal==='describe'?{columns:[s.outcome]}:goal==='correlation'?{x:s.outcome,y:s.second,method:s.method,subject:s.subject||''}:goal==='chart'?{chart_type:'histogram',column:s.outcome,bins:10}:{outcome:s.outcome,condition:s.group,level_a:s.a,level_b:s.b,subject:s.subject||'',alpha:0.05};
  if(!s.outcome)throw new Error('Выберите измеряемый показатель');
  if(goal==='correlation'&&(!s.second||s.outcome===s.second))throw new Error('Выберите второй, отличный от первого, числовой показатель');
  if(['welch','paired'].includes(goal)&&(!s.group||!s.a||!s.b||s.a===s.b))throw new Error('Выберите группирующее поле и две разные категории');
  if(goal==='paired'&&!s.subject)throw new Error('Для парного сравнения необходим ключ одного и того же участника');
  const source={id:'source',kind:'source',inputs:[],config:{dataset_id:s.datasetId,version:dataset.current_version},label:'Исходная таблица',x:30,y:40};
  const target={id:'main',kind:goal,inputs:['source'],config:cfg,label:'Основной анализ',x:300,y:40};const nodes:any[]=[source,target];
  if(s.sensitivity){nodes.push({id:'complete',kind:'drop_missing',inputs:['source'],config:{columns:s.meta.columns,mode:'any',include_blank:true},label:'Строгая очистка пропусков',x:300,y:230});
   nodes.push({id:'sensitivity',kind:goal,inputs:['complete'],config:cfg,label:'После полной очистки',x:570,y:230});}
  return {name:'Простой анализ · '+QUICK_GOALS[goal].title,description:'Создано в пошаговом режиме Research Lab 2.6. Проверяйте применимость методов.',nodes};
 }
 async preview(){const request=++this.previewRequestId;const goal=this.state.goal;const projectId=this.props.projectId;
  this.setState({busy:true,error:'',message:'',preview:null,saved:null});try{const spec=this.workflowSpec();const response=await api(u(projectId,undefined,'/workflows/preview'),'POST',{spec});
   if(request!==this.previewRequestId||projectId!==this.props.projectId)return;
   const result=checkedQuickPreview(goal,response);this.setState((prev:any)=>({preview:result,excluded:null,busy:false,message:'Расчёт выполнен. Исходная таблица не изменена.',events:[...prev.events,{stage:'Анализ',text:QUICK_GOALS[goal].title+' · предварительный расчёт',at:new Date().toLocaleString('ru-RU')}]}));}
  catch(e:any){if(request===this.previewRequestId)this.setState({busy:false,error:e.message||String(e)});}}
 async excludedRows(page:number){
   const {preview,datasetId}=this.state;if(!preview)return;
   const source=preview.spec.nodes.find((n:any)=>n.kind==='source');
   const node=preview.spec.nodes.find((n:any)=>n.id==='main');
   try{const excluded=await api(u(this.props.projectId,datasetId,'/excluded-rows'),'POST',{version:source.config.version,kind:node.kind,config:node.config,page});
     if(this.state.preview===preview)this.setState({excluded});}
   catch(e:any){if(this.state.preview===preview)this.setState({error:e.message});}
 }
 downloadResult(){const content=document.querySelector('[data-testid="quick-result"]')?.cloneNode(true) as HTMLElement;
   if(!content)return;content.querySelectorAll('button,.quick-exclusions').forEach(e=>e.remove());
   const title=QUICK_GOALS[this.state.goal].title;
   const doc=document.implementation.createHTMLDocument(title);doc.documentElement.lang='ru';
   doc.body.appendChild(doc.createElement('h1')).textContent=title;doc.body.appendChild(content);
   handoffFile(new Blob(['<!doctype html><meta charset="utf-8">',doc.documentElement.outerHTML],{type:'text/html;charset=utf-8'}),'Stat_obr_result.html');
 }
 recordDescription(result:any){if(!result){this.setState({descriptionResult:null});return;}this.setState((prev:any)=>({descriptionResult:result,events:[...prev.events,{stage:'Описательная статистика',text:'Рассчитано показателей: '+(result.variables?.length||0),at:new Date().toLocaleString('ru-RU')}]}));}
 downloadStudyReport(compact:boolean=false){const s=this.state,m=s.meta,a=this.props.audit;const title=(compact?'Краткий отчёт':'Полный протокол')+' простого анализа · Stat_obr';
  const doc=document.implementation.createHTMLDocument(title);doc.documentElement.lang='ru';
  const body=doc.body;const heading=(level:string,value:string)=>{const el=doc.createElement(level);el.textContent=value;body.appendChild(el)};
  const para=(value:string)=>{const el=doc.createElement('p');el.textContent=value;body.appendChild(el)};
  heading('h1',title);para('Создан: '+new Date().toLocaleString('ru-RU'));
  para('Проект: '+this.props.projectId+' · таблица: '+(this.props.datasets.find(d=>d.id===s.datasetId)?.name||'—')+' · версия: '+(m?.dataset?.current_version??'—'));
  heading('h2','1. Проверка качества');para('Подтверждена пользователем: '+(s.qualityChecked?'да':'нет'));
  if(a){para('Строк: '+a.rows+', пропусков: '+(a.effective_missing??a.missing)+', полных дубликатов: '+a.duplicates);
   if(!compact){const table=doc.createElement('table');table.border='1';const h=doc.createElement('tr');['Поле','Предположительный тип','Пропуски','Уникальные'].forEach(t=>{const c=doc.createElement('th');c.textContent=t;h.appendChild(c)});table.appendChild(h);
   (a.friendly_columns||[]).forEach((x:any)=>{const row=doc.createElement('tr');[x.name,x.friendly_type,x.missing,x.unique].forEach(v=>{const c=doc.createElement('td');c.textContent=String(v??'');row.appendChild(c)});table.appendChild(row)});body.appendChild(table);}}
  heading('h2','2. Описательная статистика');if(s.descriptionResult){const table=doc.createElement('table');table.border='1';const header=doc.createElement('tr');const reportHeads=compact?['Показатель','Тип','N','Пропуски','Среднее','Медиана','SD']:['Показатель','Тип','N','Пропуски','Среднее','Медиана','SD','Минимум','Максимум','Q1','Q3','IQR','Нормальность'];reportHeads.forEach(t=>{const cell=doc.createElement('th');cell.textContent=t;header.appendChild(cell)});table.appendChild(header);
   s.descriptionResult.variables.forEach((v:any)=>{const row=doc.createElement('tr');const q=v.result||{},t=q.metrics||{};const values=compact?[v.column,v.kind,q.n,q.missing,t.mean,t.median,t.sd]:[v.column,v.kind,q.n,q.missing,t.mean,t.median,t.sd,t.min,t.max,t.q1,t.q3,t.iqr,q.normality?.p_value??'—'];values.forEach(value=>{const cell=doc.createElement('td');cell.textContent=String(value??'—');row.appendChild(cell)});table.appendChild(row)});body.appendChild(table);
   if(!compact){heading('h3','Подробные характеристики и распределения');
   const labels:any={n:'Корректных наблюдений',missing:'Пропуски',mean:'Среднее',median:'Медиана',mode:'Мода',sd:'Стандартное отклонение',variance:'Дисперсия',min:'Минимум',max:'Максимум',range:'Размах',q1:'Первый квартиль',q3:'Третий квартиль',iqr:'Межквартильный размах',cv:'Коэффициент вариации (%)',skewness:'Асимметрия',kurtosis:'Эксцесс',se:'Стандартная ошибка',ci95_low:'Нижняя граница 95% ДИ среднего',ci95_high:'Верхняя граница 95% ДИ среднего'};
   for(const v of s.descriptionResult.variables){const q=v.result||{};
    heading('h4',String(v.label||v.column)+' · '+(v.kind==='numeric'?'количественная':'категориальная'));
    para('Корректных наблюдений: '+(q.n??'—')+'; пропусков: '+(q.missing??'—')+'; '+String(v.interpretation||''));
    if(v.kind==='numeric'){
     const mt=doc.createElement('table');mt.border='1';for(const [key,label] of Object.entries(labels)){const row=doc.createElement('tr');for(const value of [label,(q.metrics||{})[key]??(key==='n'?q.n:key==='missing'?q.missing:null)??'—']){const cell=doc.createElement('td');cell.textContent=String(value);row.appendChild(cell);}mt.appendChild(row);}body.appendChild(mt);
     if(q.normality)para('Нормальность: '+(q.normality.method||'не проводилась')+'; p = '+(q.normality.p_value??'—')+'. '+(q.normality.conclusion||''));
    }
    const frequencies=v.kind==='numeric'?q.distribution:q.frequencies;
    if(Array.isArray(frequencies)&&frequencies.length){const ft=doc.createElement('table');ft.border='1';const cols=v.kind==='numeric'?['left','right','n','percent','cumulative_percent']:['category','n','percent','valid_percent','cumulative_percent'];const headings=v.kind==='numeric'?['Интервал от','до','Число','%','Накопл. %']:['Категория','Число','% от всех','% заполненных','Накопл. %'];const h=doc.createElement('tr');headings.forEach(t=>{const c=doc.createElement('th');c.textContent=t;h.appendChild(c)});ft.appendChild(h);frequencies.forEach((item:any)=>{const row=doc.createElement('tr');cols.forEach(key=>{const cell=doc.createElement('td');cell.textContent=String(item[key]??'—');row.appendChild(cell)});ft.appendChild(row)});body.appendChild(ft);}
    (q.warnings||[]).forEach((warning:string)=>para('Предупреждение: '+warning));
   }
   if(Array.isArray(s.descriptionResult.groups)&&s.descriptionResult.groups.length){heading('h3','Сводки по исследовательским группам');for(const g of s.descriptionResult.groups){heading('h4',String(g.group||'Группа'));for(const v of g.variables||[]){para(String(v.column)+': n = '+v.n+'; пропуски = '+v.missing+'; '+(v.kind==='numeric'?Object.entries(v.metrics||{}).map(([k,v])=>(labels[k]||k)+': '+v).join('; '):'Категории: '+(v.frequencies||[]).map((f:any)=>f.category+' — '+f.n).join(', ')));}}}
  }}
  else para('Не проводилась в этом сеансе.');
  heading('h2','3. Аналитическая задача');para('Выбрано: '+QUICK_GOALS[s.goal].title);
  if(s.preview){if(compact){
    const node=s.preview.nodes?.find((v:any)=>v.node_id==='main');const stats=node?.statistics;
    if(s.goal==='describe'&&Array.isArray(stats))stats.forEach((v:any)=>para(String(v.column)+': n = '+(v.n??'—')+', среднее = '+fmt(v.mean)+', медиана = '+fmt(v.median)+', SD = '+fmt(v.sd)));
    else if(s.goal==='correlation')para('Коэффициент связи: '+fmt(stats?.coefficient)+'; n = '+(stats?.n??'—')+'; p = '+pFmt(stats?.p_value));
    else if(s.goal==='welch'||s.goal==='paired'){const x=stats?.result||{};para('Разница B − A: '+fmt(x.difference_b_minus_a)+'; p = '+pFmt(x.p_value)+'; размер эффекта: '+fmt(x.effect_size)+'; nA = '+(x.n_a??'—')+'; nB = '+(x.n_b??'—'));}
    else para('График рассчитан. Таблицу и параметры сохраните из полного протокола.');
    const warnings=[...(Array.isArray(stats?.warnings)?stats.warnings:[]),...(Array.isArray(stats?.assessment?.warnings)?stats.assessment.warnings:[])];warnings.forEach((w:string)=>para('Предупреждение: '+w));
   }else{const pre=doc.createElement('pre');pre.textContent=JSON.stringify({spec:s.preview.spec,nodes:s.preview.nodes,comparisons:s.preview.comparisons||null},null,2);body.appendChild(pre);}}else para('Расчёт ещё не выполнен.');
  heading('h2','4. История изменений исходных данных (версии)');(this.props.versions||[]).slice().reverse().forEach((v:any)=>para('Версия '+v.number+' · '+(v.created_at||'')+' · '+(v.operation||v.description||'Снимок набора данных')));
  heading('h2','5. Ход работы в простом анализе');s.events.forEach((e:any)=>para(e.at+' · '+e.stage+' · '+e.text));
  para('Автоматическая классификация шкал и замены пропусков требуют экспертной проверки. Другие изменения набора данных сохраняются в истории версий проекта.');
  const styles=doc.createElement('style');styles.textContent='body{font:14px/1.5 Arial,sans-serif;max-width:1100px;margin:32px auto;padding:15px;color:#243e43}table{border-collapse:collapse;width:100%;margin:14px 0}th,td{padding:6px 9px;text-align:left;border:1px solid #bbcaca}pre{white-space:pre-wrap;overflow-wrap:anywhere}h1,h2{color:#176b61}';doc.head.appendChild(styles);
  handoffFile(new Blob(['<!doctype html>',doc.documentElement.outerHTML],{type:'text/html;charset=utf-8'}),compact?'Stat_obr_kratkii_otchet.html':'Stat_obr_protokol_issledovaniya.html');
 }
 async save(){const preview=this.state.preview;if(!preview)return;this.setState({busy:true,error:'',message:''});try{
   const base=u(this.props.projectId,undefined,'/workflows');const wf=await api(base,'POST',{spec:preview.spec});
   const run=await api(base+'/'+wf.id+'/runs','POST',{expected_revision:wf.revision});
   this.setState((prev:any)=>({saved:{id:wf.id,runId:run.id},busy:false,message:'Результат и схема сохранены в истории проекта.',events:[...prev.events,{stage:'Сохранение',text:'Workflow '+wf.id+' / запуск '+run.id,at:new Date().toLocaleString('ru-RU')}]}));
  }catch(e:any){this.setState({busy:false,error:e.message||String(e)});}
 }
  confirmQuality(){
   const audit=this.props.audit;
   if(!audit)return;
   if(!this.state.qualityChecked){
     const event={stage:'Качество',text:'Проверено '+audit.rows+' записей, пропусков '+(audit.effective_missing??audit.missing)+', дубликатов '+audit.duplicates,at:new Date().toLocaleString('ru-RU')};
     this.setState((prev:any)=>({qualityChecked:true,events:[...prev.events,event]}));
   }
   this.openStage('describe');
  }
  openStage(stage:string){this.setState({stage});if(typeof window!=='undefined')window.scrollTo(0,0);}
 render(){const s=this.state;const m=s.meta;const num:string[]=m?.numeric||[];const cols:string[]=m?.columns||[];const categories:string[]=m?.categories||[];
  const stat=s.preview?.nodes?.find((x:any)=>x.node_id==='main');const clean=s.preview?.nodes?.find((x:any)=>x.node_id==='sensitivity');const analysis=stat?.statistics;const cleanAnalysis=clean?.statistics;
  const grouping=['welch','paired'].includes(s.goal);const options=(arr:string[])=>arr.map((c:string)=><option key={c} value={c}>{c}</option>);
  const measured=num;
  return <div className="quick-page">
   <div className="quick-context"><span>Текущая таблица: <strong>{this.props.datasets.find(d=>d.id===s.datasetId)?.name||'не выбрана'}</strong>{m?' · '+m.total+' строк':''}</span>
     <div className="quick-view-actions"><div className="quick-detail-switch" role="group" aria-label="Объём информации в простом анализе">
       <button type="button" aria-pressed={s.detailLevel==='brief'} className={s.detailLevel==='brief'?'selected':''} onClick={()=>this.setState({detailLevel:'brief'})}>Кратко</button>
       <button type="button" aria-pressed={s.detailLevel==='full'} className={s.detailLevel==='full'?'selected':''} onClick={()=>this.setState({detailLevel:'full'})}>Подробно</button>
     </div><button className="btn subtle" onClick={this.props.onAdvanced}>Расширенный анализ <I n="arrow" size={15}/></button></div></div>
   {this.props.datasets.length?<nav className="quick-research-map" aria-label="Этапы простого анализа">
     {[[1,'Выбор таблицы','data',true],[2,'Проверка качества','quality',s.qualityChecked],[3,'Описание показателей','describe',Boolean(s.descriptionResult)],[4,'Дополнительный анализ','question',Boolean(s.preview)],[5,'Результат и отчёт','result',Boolean(s.preview||s.descriptionResult)]].map((it:any)=><a key={it[0]} data-stage={it[2]} aria-label={it[1]} aria-current={s.stage===it[2]?'step':undefined} className={'quick-map-link '+(it[3]?'completed ':'')+(s.stage===it[2]?'active':'')} href={'#quick-step-'+it[2]} onClick={()=>this.openStage(it[2])}><span className="quick-map-index" aria-hidden="true">{it[3]?'✓':it[0]}</span><span>{it[1]}</span></a>)}

   </nav>:null}
   {!this.props.datasets.length?<div className="empty-card"><h2>Сначала нужна таблица</h2><p>Загрузите CSV, Excel или JSON. Далее программа покажет доступные показатели и предложит задачи.</p><button className="btn primary" onClick={this.props.onData}>Загрузить данные</button></div>:<div className="quick-steps">
   <section hidden={s.stage!=='data'} id="quick-step-data" className="panel quick-step quick-step-data"><div className="quick-step-top"><span className="quick-num">1</span><div><h3>Исходная таблица</h3><p>Проверьте название таблицы и первые строки перед анализом.</p></div></div>
     {field('Таблица',<select aria-label="Таблица быстрого анализа" value={s.datasetId} onChange={(e:any)=>{this.load(e.target.value);this.props.onChooseDataset(e.target.value);}}>{this.props.datasets.map(d=><option key={d.id} value={d.id}>{d.name} · версия {d.current_version}</option>)}</select>)}
     {m?<div className="quick-meta">{chip(m.total+' строк','teal')}{chip(cols.length+' столбцов')}{chip(num.length+' числовых показателей')}{!num.length?<span className="stat-issue">Автоматически не распознаны количественные показатели — проверьте типы столбцов.</span>:null}</div>:<p className="text-note">Загружаем паспорт таблицы…</p>}
     {m?.rows?.length?<details className="quick-table-sample"><summary>Посмотреть первые строки</summary><div className="data-scroll"><table className="data-table"><thead><tr>{cols.map(c=><th key={c}>{c}</th>)}</tr></thead><tbody>{m.rows.slice(0,3).map((row:any,i:number)=><tr key={i}>{cols.map(c=><td key={c}>{exactCell(row[c])}</td>)}</tr>)}</tbody></table></div></details>:null}
   </section>
   <section hidden={s.stage!=='quality'} id="quick-step-quality" className="panel quick-step quick-step-quality"><div className="quick-step-top"><span className="quick-num">2</span><div><h3>Проверьте качество данных</h3><p>Проверьте пропуски, повторы и типы показателей. Исправлять всё необязательно — сначала оцените влияние на исследование.</p></div></div>
     {this.props.audit?<div><div className="quick-meta">{chip('Пропуски: '+(this.props.audit.effective_missing??this.props.audit.missing),(this.props.audit.effective_missing??this.props.audit.missing)?'warning':'teal')}{chip('Полные дубли: '+this.props.audit.duplicates,this.props.audit.duplicates?'warning':'teal')}{chip('Строк: '+this.props.audit.rows)}</div>
       <div className="quick-quality-tools">{this.props.qualityTools}</div>
       <div className="quick-quality-summary"><div><strong>Что нужно проверить</strong><small>Понятные названия типов — предварительная подсказка, а не окончательное решение.</small></div>{(this.props.audit.friendly_columns||[]).filter((x:any)=>x.missing||x.warning).length===0?<p>Проблем по автоматической проверке не найдено. Проверьте смысл показателей.</p>:<ul>{(this.props.audit.friendly_columns||[]).filter((x:any)=>x.missing||x.warning).slice(0,s.detailLevel==='brief'?4:undefined).map((x:any)=><li key={x.name}><strong>{x.name}</strong> · {x.friendly_type}{x.missing?' · '+x.missing+' пропусков':''} <small>{x.warning||'Проверьте измерительную шкалу'}</small></li>)}</ul>}
 <details className="quick-type-details" open={s.detailLevel==='full'||s.typeDetailsOpen} onToggle={(e:any)=>{if(s.detailLevel==='brief'&&e.currentTarget.open!==s.typeDetailsOpen)this.setState({typeDetailsOpen:e.currentTarget.open});}}><summary>Показать типы всех {this.props.audit.friendly_columns?.length||0} показателей</summary><div className="data-scroll"><table className="data-table"><thead><tr><th>Показатель</th><th>Предполагаемый тип</th><th>Пропуски</th><th>Проверка</th></tr></thead><tbody>{(this.props.audit.friendly_columns||[]).map((x:any)=><tr key={x.name}><td>{x.name}</td><td>{x.friendly_type}</td><td>{x.missing}</td><td>{x.warning||'Проверить смысл переменной'}</td></tr>)}</tbody></table></div></details></div>




     </div>:<p className="text-note">Подготавливаем рекомендации по качеству…</p>}
   </section>
   <section hidden={s.stage!=='describe'} id="quick-step-describe" className="quick-description-stage quick-step quick-step-describe"><div className="quick-step-top"><span className="quick-num">3</span><div><h3>Описательная статистика</h3><p>Выберите нужные показатели, получите характеристики и графики, не переходя в другой раздел.</p></div></div>
     {m?<DescriptiveStudioView key={s.datasetId+'|'+(m.dataset?.current_version||'')} projectId={this.props.projectId} datasets={this.props.datasets} defaultDatasetId={s.datasetId} compact={s.detailLevel==='brief'} onRequestFull={()=>this.setState({detailLevel:'full'})} onResult={(v:any)=>this.recordDescription(v)}/>:null}
   </section>
   <section hidden={s.stage!=='question'} id="quick-step-question" className="panel quick-step quick-step-question"><div className="quick-step-top"><span className="quick-num">4</span><div><h3>Что ещё хотите узнать?</h3><p>Необязательный этап: сравните группы, проверьте связь или постройте график.</p></div></div>
    <div className="quick-goals">{Object.keys(QUICK_GOALS).map(goal=><button className={'quick-goal '+(s.goal===goal?'active':'')} key={goal} onClick={()=>this.selected('goal',goal)}><I n={QUICK_GOALS[goal].icon} size={17}/><strong>{QUICK_GOALS[goal].title}</strong></button>)}</div><p className="quick-goal-explainer">{QUICK_GOALS[s.goal].subtitle}</p>
    {m?<div className="quick-controls">
     {field('Показатель',<select aria-label="Показатель быстрого анализа" value={s.outcome} onChange={(e:any)=>this.selected('outcome',e.target.value)}>{options(measured)}</select>,'Показатели определены по всей таблице. Если поле отсутствует, проверьте его тип и пустые значения в паспорте переменных.')}
     {s.goal==='correlation'?field('Второй показатель',<select aria-label="Второй показатель" value={s.second} onChange={(e:any)=>this.selected('second',e.target.value)}><option value="">Выберите показатель</option>{options(measured.filter((c:string)=>c!==s.outcome))}</select>):null}
     {grouping?<div className="quick-group-fields">{field('Столбец с группами / условиями',<select aria-label="Столбец групп быстрого анализа" value={s.group} onChange={(e:any)=>this.updateGroup(e.target.value)}><option value="">Выберите поле</option>{options(categories)}</select>)}
       {field('Первая группа / до',<select aria-label="Группа A быстрого анализа" value={s.a} onChange={(e:any)=>this.selected('a',e.target.value)}>{options(this.categoryValues(s.group))}</select>)}
       {field('Вторая группа / после',<select aria-label="Группа B быстрого анализа" value={s.b} onChange={(e:any)=>this.selected('b',e.target.value)}>{options(this.categoryValues(s.group))}</select>)}</div>:null}
     {s.goal==='correlation'?field('Метод связи',<select aria-label="Метод быстрого анализа" value={s.method} onChange={(e:any)=>this.selected('method',e.target.value)}><option value="pearson">Пирсон — линейная связь</option><option value="spearman">Спирмен — ранговая связь</option></select>):null}
     {(['correlation','welch','paired'].includes(s.goal))?field('ID наблюдения / участника',<select aria-label="Идентификатор быстрого анализа" value={s.subject} onChange={(e:any)=>this.selected('subject',e.target.value)}><option value="">Не указан</option>{options(cols)}</select>,'Измеряли одних и тех же людей до и после? Выберите столбец, в котором у человека одинаковый ID в обоих визитах. Для независимых — рекомендуем.') :null}
    </div>:null}
    {s.detailLevel==='full'?<label className="quick-optional"><input type="checkbox" checked={s.sensitivity} onChange={(e:any)=>this.selected('sensitivity',e.target.checked)}/><span><strong>Сравнить с полной очисткой пропусков</strong><small>Дополнительная ветка исключит строки с любыми пустыми полями. Это анализ чувствительности, а не способ получить более выгодное p-value.</small></span></label>:s.sensitivity?<p className="quick-brief-note">Включён анализ чувствительности. Для изменения перейдите в режим «Подробно».</p>:null}
   </section>
   <section hidden={s.stage!=='result'} id="quick-step-result" className="panel quick-step quick-step-result"><div className="quick-step-top"><span className="quick-num">5</span><div><h3>Результат и протокол</h3><p>Рассчитайте выбранную задачу или скачайте протокол уже выполненных этапов.</p></div></div>
     <div className="form-actions"><button className="btn secondary" disabled={s.busy||!m} onClick={()=>this.preview()}>{s.busy?'Вычисляем…':s.preview?'Повторить расчёт':'Рассчитать'} <I n="arrow" size={15}/></button>{s.preview?<button className="btn secondary" disabled={s.busy||Boolean(s.saved)} onClick={()=>this.save()}>{s.saved?'Сохранено':'Сохранить расчёт и схему'}</button>:null}</div>
     {s.error?<div className="stat-issue critical" role="alert"><I n="alert" size={17}/><div><strong>Не удалось выполнить расчёт.</strong><p>{typeof s.error==='string'?s.error:'Ошибка обработки ответа сервера.'}</p><small>Проверьте выбранные поля, наличие значений и структуру повторных измерений. Данные не изменены.</small></div></div>:null}
     {s.message?<div className="note-strip" role="status"><I n="check"/>{s.message}</div>:null}
     {stat?<div className="quick-result" data-testid="quick-result">
        <h3>Основной результат</h3><p>{this.props.datasets.find(d=>d.id===s.datasetId)?.name} · версия {m?.dataset?.current_version} · строк в таблице {m?.total}</p>{s.goal==='describe'?<div className="data-scroll"><table className="data-table"><thead><tr><th>Показатель</th><th>Число значений</th><th>Среднее</th><th>Медиана</th><th>Стандартное отклонение</th><th>Пропусков</th></tr></thead><tbody>{(Array.isArray(analysis)?analysis:[]).map((a:any)=><tr key={a.column}><td>{a.column}</td><td>{a.n}</td><td>{fmt(a.mean)}</td><td>{fmt(a.median)}</td><td>{fmt(a.sd)}</td><td>{a.missing}</td></tr>)}</tbody></table></div>:null}
        {s.goal==='correlation'?<div className="quick-metrics"><div><small>Корреляция</small><strong>{fmt(analysis?.coefficient)}</strong></div><div><small>Число полных пар</small><strong>{analysis?.n??'—'}</strong></div><div><small>p-value</small><strong>{pFmt(analysis?.p_value)}</strong></div></div>:null}
        {s.goal==='correlation'&&analysis?.method==='spearman'&&!analysis?.p_method?<p className="text-note">Исторический расчёт: метод p-value не зафиксирован. Пересчитайте по исходным данным.</p>:null}
        {grouping?<div className="quick-metrics"><div><small>Разница B − A</small><strong>{fmt(analysis?.result?.difference_b_minus_a)}</strong></div>{s.detailLevel==='full'?<div><small>95% ДИ: нижняя граница</small><strong>{fmt(analysis?.result?.ci_low)}</strong></div>:null}{s.detailLevel==='full'?<div><small>95% ДИ: верхняя граница</small><strong>{fmt(analysis?.result?.ci_high)}</strong></div>:null}<div><small>p-value</small><strong>{pFmt(analysis?.result?.p_value)}</strong></div><div><small>Размер эффекта</small><strong>{fmt(analysis?.result?.effect_size)}</strong></div></div>:null}
        {grouping&&analysis?.assessment?<div className="quick-method-notes"><strong>Проверка структуры сравнения</strong><div className="quick-meta">{chip('Группа A: '+analysis.result?.n_a)}{chip('Группа B: '+analysis.result?.n_b)}{analysis.result?.n_pairs?chip('Пар: '+analysis.result.n_pairs,'teal'):null}</div>{(Array.isArray(analysis.assessment.warnings)?analysis.assessment.warnings:[]).map((w:string,i:number)=><p key={i}><I n="alert" size={15}/> {w}</p>)}</div>:null}
        {s.goal==='correlation'&&analysis?.warnings?.length?<div className="quick-method-notes"><strong>На что обратить внимание</strong>{(Array.isArray(analysis.warnings)?analysis.warnings:[]).map((w:string,i:number)=><p key={i}><I n="alert" size={15}/> {w}</p>)}</div>:null}
        {s.goal==='chart'&&Array.isArray(stat.chart?.items)?<div className="wf-chart"><h4>{stat.chart.title}</h4><div className="wf-chart-bars">{stat.chart.items.slice(0,200).map((x:any,i:number)=><div className="wf-chart-row" key={i}><span>{x.label}</span><div className="wf-chart-track"><div className="wf-chart-fill" style={{width:Math.max(0,100*x.value/Math.max(1,...stat.chart.items.map((v:any)=>v.value)))+'%'}}/></div><strong>{x.value}</strong></div>)}</div></div>:null}
        {clean?<div className="quick-metrics"><div><small>Строк после строгой очистки</small><strong>{clean.rows}</strong></div><div><small>Удалено строк</small><strong>{m.total-clean.rows}</strong></div></div>:null}
        {(s.detailLevel==='full'?(Array.isArray(s.preview.comparisons?.groups)?s.preview.comparisons.groups:[]):[]).filter((g:any)=>g&&Array.isArray(g.scenarios)).map((g:any,i:number)=><div className="quick-comparison" key={i}><h4>Сравнение сценариев: {g.metric}</h4><div className="data-scroll"><table className="data-table"><thead><tr><th>Ветка</th><th>N</th><th>Оценка</th><th>p-value</th></tr></thead><tbody>{g.scenarios.map((v:any)=><tr key={v.node_id}><td>{v.label}</td><td>{v.n??'—'}</td><td>{fmt(v.estimate)}</td><td>{v.p_value===null?'—':pFmt(v.p_value)}</td></tr>)}</tbody></table></div><p className="text-note">{s.preview.comparisons.notice}</p></div>)}
        <div className="form-actions"><button className="btn secondary" onClick={()=>this.downloadResult()}>Скачать этот результат</button>{s.detailLevel==='full'?<button className="btn secondary" onClick={()=>this.excludedRows(1)}>Посмотреть исключённые строки</button>:null}</div>
        {s.detailLevel==='full'&&s.excluded?<div className="quick-exclusions"><p>Исключено из основного расчёта: {s.excluded.total} строк.</p>{s.excluded.rows.map((r:any)=><p key={r.row}>Строка данных {r.row} · {r.reason}</p>)}{s.excluded.page>1?<button onClick={()=>this.excludedRows(s.excluded.page-1)}>Назад</button>:null}{s.excluded.page*50<s.excluded.total?<button onClick={()=>this.excludedRows(s.excluded.page+1)}>Далее</button>:null}</div>:null}
        <details className="quick-explain"><summary>Что означают эти числа?</summary><p>p-value не является вероятностью истинности гипотезы. Доверительный интервал характеризует точность оценки в рамках выбранной модели. Различие результатов после очистки может быть связано с изменением состава наблюдений.</p><p>Программа не доказывает причинность, применимость метода к вашему дизайну или эквивалентность групп. Проверьте предпосылки и описание переменных до публикации.</p></details>
        {s.saved?<p className="text-note">Схема сохранена в Workflow Studio. Для изменения параметров откройте расширенный редактор и выберите сохранённую схему.</p>:null}
     </div>:<div className="quick-placeholder"><I n="analysis" size={23}/> {s.descriptionResult?'В отчёт включена описательная статистика. Показателей: '+s.descriptionResult.variables.length+'.':'Отчёт можно скачать по выполненным этапам. Для числового результата выберите задачу на предыдущем шаге.'}</div>}
     <div className="form-actions"><button className="btn secondary" onClick={()=>this.downloadStudyReport(true)}>Краткий отчёт (HTML)</button><button className="btn secondary" onClick={()=>this.downloadStudyReport()}>Скачать итоговый протокол всех этапов (HTML)</button></div>
   </section>
    <div className="quick-stage-footer" aria-label="Навигация между этапами">
      <button className="btn secondary" disabled={s.stage==='data'} onClick={()=>this.openStage(({quality:'data',describe:'quality',question:'describe',result:'question'} as any)[s.stage]||'data')}><I n="arrow" size={14}/> Назад</button>
      {s.stage==='quality'?<div className="quick-footer-options"><button className="btn subtle" onClick={()=>this.openStage('describe')}>Пропустить проверку</button><button className="btn primary" disabled={!this.props.audit} onClick={()=>this.confirmQuality()}>Проверено · к описанию</button></div>:null}
      {s.stage==='data'?<button className="btn primary" onClick={()=>this.openStage('quality')}>Проверить качество <I n="arrow" size={14}/></button>:null}
      {s.stage==='describe'?<button className="btn primary" onClick={()=>this.openStage('question')}>К выбору задачи <I n="arrow" size={14}/></button>:null}
      {s.stage==='question'?<div className="quick-footer-options"><button className="btn secondary" onClick={()=>this.openStage('result')}>К отчёту без расчёта</button><button className="btn primary" disabled={s.busy||!m} onClick={()=>{this.openStage('result');this.preview();}}>Рассчитать и посмотреть результат <I n="arrow" size={14}/></button></div>:null}
    </div>
   </div>}
  </div>;
 }
}

class WorkflowStudioView extends React.Component<{projectId:string;datasets:Dataset[];onPublished:()=>Promise<void>},any>{
 dragMove:any=null;dragStop:any=null;
 constructor(props:any){super(props);this.state={items:[],workflowId:'',revision:0,name:'Новый исследовательский процесс',description:'',nodes:[],selected:'',result:null,runs:[],lastRun:null,busy:false,error:'',notice:'',previewNode:'',publishName:'Набор после обработки',showHelp:false,programs:[],programId:'',hypotheses:[],hypothesisId:'',researchLink:null};}
 componentDidMount(){this.reload();this.loadResearch();}
 componentDidUpdate(old:any){if(old.projectId!==this.props.projectId){this.setState({workflowId:'',revision:0,nodes:[],selected:'',result:null,lastRun:null,programId:'',hypothesisId:'',researchLink:null},()=>{this.reload();this.loadResearch();});}}
 componentWillUnmount(){if(this.dragMove)window.removeEventListener('mousemove',this.dragMove);if(this.dragStop)window.removeEventListener('mouseup',this.dragStop);}
 base(){return u(this.props.projectId,undefined,'/workflows');}
 async task(fn:()=>Promise<any>,success?:string){this.setState({busy:true,error:'',notice:''});try{const r=await fn();this.setState({busy:false,notice:success||''});return r;}catch(e:any){this.setState({busy:false,error:e.message||String(e)});return null;}}
 async loadResearch(){try{const res=await api(u(this.props.projectId,undefined,'/research'));this.setState({programs:res.programs||[]});}catch(e){this.setState({programs:[]});}}
 async selectProgram(programId:string,selected=''){if(!programId){this.setState({programId:'',hypothesisId:'',hypotheses:[]});return;}try{const result=await api(u(this.props.projectId,undefined,'/research/')+programId);this.setState({programId,hypothesisId:selected,hypotheses:result.hypotheses||[]});}catch(e:any){this.setState({error:String(e)});}}
 async attachResearch(){const s=this.state;if(!s.workflowId||!s.programId)return;const res=await this.task(()=>api(this.base()+'/'+s.workflowId+'/research-link','POST',{program_id:s.programId,hypothesis_id:s.hypothesisId||null}),'Схема привязана к исследовательской программе');if(res)this.setState({researchLink:res});}
 async reload(){const res=await this.task(()=>api(this.base()));if(res)this.setState({items:res.workflows});}
 async open(id:string){if(!id){this.setState({workflowId:'',revision:0,name:'Новый исследовательский процесс',description:'',nodes:[],selected:'',lastRun:null,result:null,runs:[],error:'',programId:'',hypothesisId:'',hypotheses:[],researchLink:null});return;}
  const res=await this.task(()=>api(this.base()+'/'+id));if(!res)return;
  const runs=await this.task(()=>api(this.base()+'/'+id+'/runs'));
  this.setState({workflowId:id,revision:res.revision,name:res.spec.name,description:res.spec.description,nodes:res.spec.nodes,selected:res.spec.nodes[0]?.id||'',runs:runs?.runs||[],result:null,lastRun:null,researchLink:res.research_link||null});if(res.research_link){await this.selectProgram(res.research_link.program_id,res.research_link.hypothesis_id||'');}
 }
 spec(){return {name:this.state.name,description:this.state.description,nodes:this.state.nodes};}
 changeNode(id:string,updates:any){this.setState((s:any)=>({nodes:s.nodes.map((n:any)=>n.id===id?{...n,...updates}:n),result:null,lastRun:null}));}
 changeCfg(id:string,key:string,value:any){this.setState((s:any)=>({nodes:s.nodes.map((n:any)=>n.id===id?{...n,config:{...n.config,[key]:value}}:n),result:null,lastRun:null}));}
 add(kind:string){const n=this.state.nodes;const id='n'+(Math.max(0,...n.map((e:any)=>Number(String(e.id).replace(/^n/,''))||0))+1);
  const first=this.props.datasets[0];const config=kind==='source'?{dataset_id:first?.id||'',version:first?.current_version||1}:{...WF_CONFIG[kind]};
  const previous=n.length?( [...n].reverse().find((x:any)=>!['welch','paired','correlation','describe','chart'].includes(x.kind))?.id||''):'';const inputs=kind==='source'?[]:kind==='merge'?[previous,'']:[previous];
  const node={id,kind,label:WF_KINDS[kind],inputs,config,x:35+Math.floor(n.length/3)*245,y:35+(n.length%3)*170};
  this.setState({nodes:[...n,node],selected:id,result:null,lastRun:null});
 }
 remove(id:string){this.setState((s:any)=>({nodes:s.nodes.filter((n:any)=>n.id!==id).map((n:any)=>({...n,inputs:n.inputs.map((x:string)=>x===id?'':x)})),selected:s.selected===id?'':s.selected,result:null,lastRun:null}));}
 updateInput(node:any,index:number,value:string){const inputs=[...node.inputs];inputs[index]=value;this.changeNode(node.id,{inputs});}
 drag(id:string,e:any){if(e.button!==0)return;e.preventDefault();const node=this.state.nodes.find((n:any)=>n.id===id);if(!node)return;
  const xx=e.clientX,yy=e.clientY,x=node.x,y=node.y;
  if(this.dragMove)window.removeEventListener('mousemove',this.dragMove);if(this.dragStop)window.removeEventListener('mouseup',this.dragStop);
  this.dragMove=(ev:MouseEvent)=>{this.changeNode(id,{x:Math.max(0,Math.min(3000,Math.round(x+ev.clientX-xx))),y:Math.max(0,Math.min(3000,Math.round(y+ev.clientY-yy)))});};
  this.dragStop=()=>{window.removeEventListener('mousemove',this.dragMove);window.removeEventListener('mouseup',this.dragStop);this.dragMove=null;this.dragStop=null;};
  window.addEventListener('mousemove',this.dragMove);window.addEventListener('mouseup',this.dragStop);
 }
 async preview(){const res=await this.task(()=>api(this.base()+'/preview','POST',{spec:this.spec()}),'Граф проверен: вычисления выполнены без сохранения');if(res)this.setState({result:res,lastRun:null,previewNode:res.nodes[res.nodes.length-1]?.node_id||''});}
 async save(){const id=this.state.workflowId;const res=await this.task(()=>api(id?this.base()+'/'+id:this.base(),id?'PUT':'POST',id?{expected_revision:this.state.revision,spec:this.spec()}:{spec:this.spec()}),'Схема сохранена с новой ревизией');if(res){this.setState({workflowId:res.id,revision:res.revision,result:null,lastRun:null});await this.reload();this.setState({notice:'Схема сохранена с новой ревизией'});}}
 async run(){if(!this.state.workflowId)return;const res=await this.task(()=>api(this.base()+'/'+this.state.workflowId+'/runs','POST',{expected_revision:this.state.revision}),'Запуск сохранён в истории');if(res){this.setState({result:res,lastRun:res,previewNode:res.nodes[res.nodes.length-1]?.node_id||''});const history=await api(this.base()+'/'+this.state.workflowId+'/runs');this.setState({runs:history.runs});}}
 async publish(){const s=this.state;if(!s.workflowId||!s.lastRun||!s.previewNode)return;
  const res=await this.task(()=>api(this.base()+'/'+s.workflowId+'/publish','POST',{run_id:s.lastRun.id,node_id:s.previewNode,name:s.publishName}),'Результат сохранён отдельной таблицей');if(res)await this.props.onPublished();}
 async rebase(){const changed=this.state.nodes.map((n:any)=>n.kind==='source'?{...n,config:{...n.config,version:this.props.datasets.find(d=>d.id===n.config.dataset_id)?.current_version||n.config.version}}:n);this.setState({nodes:changed,result:null,lastRun:null,notice:'Новые версии источников выбраны. Проверьте и сохраните новую ревизию перед запуском.'});}
 viewField(label:string,value:any,onChange:(value:string)=>void,placeholder=''){return field(label,<input value={wfString(value)} placeholder={placeholder} onChange={(e:any)=>onChange(e.target.value)}/>);}
 configEditor(node:any){const c=node.config,k=node.kind;const change=(key:string,value:any)=>this.changeCfg(node.id,key,value);const val=(key:string,txt:string,placeholder='')=>this.viewField(txt,c[key],(v:string)=>change(key,v),placeholder);const cols=(key:string,txt:string)=>this.viewField(txt,c[key],(v:string)=>change(key,wfComma(v)),'Поле A, Поле B');
  if(k==='source')return <div className="wf-settings-grid">
   {field('Набор данных',<select aria-label="Источник workflow" value={c.dataset_id||''} onChange={(e:any)=>{const d=this.props.datasets.find(x=>x.id===e.target.value);this.changeNode(node.id,{config:{dataset_id:e.target.value,version:d?.current_version||1}});}}>{this.props.datasets.map(d=><option key={d.id} value={d.id}>{d.name} · v{d.current_version}</option>)}</select>)}
   {field('Закреплённая версия',<input type="number" min="1" value={c.version||1} onChange={(e:any)=>change('version',Number(e.target.value))}/>)}
  </div>;
  if(k==='select')return cols('columns','Оставить столбцы (через запятую)');
  if(k==='filter')return <div className="wf-settings-grid">{val('column','Столбец')}{field('Оператор',<select value={c.operator||'eq'} onChange={(e:any)=>change('operator',e.target.value)}><option value="eq">Равно</option><option value="ne">Не равно</option><option value="gt">Больше</option><option value="ge">Больше или равно</option><option value="lt">Меньше</option><option value="le">Меньше или равно</option><option value="contains">Содержит текст</option><option value="missing">Отсутствует</option><option value="present">Заполнено</option></select>)}{!['missing','present'].includes(c.operator)?val('value','Значение фильтра'):null}</div>;
  if(k==='drop_missing')return <div className="wf-settings-grid">{cols('columns','Поля для проверки')}{field('Удалять строку',<select value={c.mode||'any'} onChange={(e:any)=>change('mode',e.target.value)}><option value="any">Если пусто хотя бы одно поле</option><option value="all">Если пусты все поля</option></select>)}<label className="wf-check"><input type="checkbox" checked={c.include_blank!==false} onChange={(e:any)=>change('include_blank',e.target.checked)}/> Считать пробелы и пустые строки пропусками</label></div>;
  if(k==='derive')return <div className="wf-settings-grid">{val('target','Новый столбец')}{val('formula','Формула','col("score") * 2')}</div>;
  if(k==='merge')return <div className="wf-settings-grid">{val('left_key','Ключ слева')}{val('right_key','Ключ справа')}{field('Тип объединения',<select value={c.how||'inner'} onChange={(e:any)=>change('how',e.target.value)}><option value="inner">Только совпадения</option><option value="left">Все строки слева</option></select>)}<p className="text-note">Требуются уникальные непустые ключи в обоих источниках. Неоднозначные совпадения блокируются.</p></div>;
  if(k==='describe')return cols('columns','Числовые показатели');
  if(k==='welch'||k==='paired')return <div className="wf-settings-grid">{val('outcome','Измеряемый показатель')}{val('condition','Столбец групп')}{val('level_a','Группа A')}{val('level_b','Группа B')}{val('subject','Ключ участника (рекомендуется)')}{field('Уровень α',<select value={c.alpha||0.05} onChange={(e:any)=>change('alpha',Number(e.target.value))}><option value="0.01">0,01</option><option value="0.05">0,05</option><option value="0.1">0,10</option></select>)}</div>;
  if(k==='correlation')return <div className="wf-settings-grid">{val('x','Показатель X')}{val('y','Показатель Y')}{val('subject','Уникальный ID наблюдения (рекомендуется)')}{field('Метод',<select aria-label="Метод корреляции" value={c.method||'pearson'} onChange={(e:any)=>change('method',e.target.value)}><option value="pearson">Пирсон</option><option value="spearman">Спирмен</option></select>)}<p className="text-note">Пары с пропусками исключаются. Не используйте повторные измерения без специальной модели.</p></div>;
  if(k==='chart')return <div className="wf-settings-grid">{field('Тип графика',<select aria-label="Тип графика" value={c.chart_type||'histogram'} onChange={(e:any)=>change('chart_type',e.target.value)}><option value="histogram">Гистограмма</option><option value="group_mean">Средние по группам</option></select>)}{val('column','Числовой показатель')}{c.chart_type==='group_mean'?val('group','Категория / группа'):field('Интервалов',<input aria-label="Количество интервалов" type="number" min="3" max="24" value={c.bins||10} onChange={(e:any)=>change('bins',Number(e.target.value))}/>)}<p className="text-note">В истории сохраняются только агрегированные значения графика, не персональные записи.</p></div>;
  return null;
 }
 render(){const s=this.state;const current=s.nodes.find((n:any)=>n.id===s.selected);const nodes=s.nodes;const maxX=Math.max(920,...nodes.map((n:any)=>n.x+245));const maxY=Math.max(480,...nodes.map((n:any)=>n.y+155));const graph=s.result;const selectedReport=graph?.nodes?.find((n:any)=>n.node_id===s.previewNode);const example=graph?.previews?.[s.previewNode];const canPublish=Boolean(s.lastRun&&example&&selectedReport&&['source','select','filter','drop_missing','derive','merge'].includes(selectedReport.kind));return <div className="wf-page">
  <section className="panel wf-header"><div className="wf-heading"><div><h3>Исполняемые исследовательские процессы</h3><p>Связывайте источники, преобразования и статистику. Схема не изменяет исходные файлы.</p></div>{chip(s.workflowId?'Ревизия '+s.revision:'Новый процесс','teal')}</div>
    <div className="wf-header-fields">{field('Открыть сохранённую схему',<select aria-label="Сохранённые workflows" value={s.workflowId} onChange={(e:any)=>this.open(e.target.value)}><option value="">Новая схема</option>{s.items.map((x:any)=><option value={x.id} key={x.id}>{x.spec.name} · r{x.revision}{x.stale?' · устарела':''}</option>)}</select>)}{this.viewField('Название workflow',s.name,(v:string)=>this.setState({name:v,result:null}),'Название исследования')}{this.viewField('Назначение',s.description,(v:string)=>this.setState({description:v,result:null}))}</div>
    <div className="form-actions"><button className="btn subtle" onClick={()=>this.open('')}>Новая схема</button><button className="btn secondary" disabled={s.busy||!nodes.length} onClick={()=>this.preview()}>Проверить и вычислить</button><button className="btn primary" disabled={s.busy||!nodes.length} onClick={()=>this.save()}>Сохранить схему</button><button className="btn primary" disabled={s.busy||!s.workflowId||!nodes.length} onClick={()=>this.run()}>Запустить и записать в историю</button></div>
    {s.error?<div className="stat-issue critical" role="alert"><I n="alert" size={16}/>{s.error}</div>:null}{s.notice?<div className="note-strip" role="status"><I n="check" size={16}/>{s.notice}</div>:null}
  </section>
  <section className="panel wf-research-link"><header className="panel-head"><div><h3>Связь с научным исследованием</h3><p>Необязательная привязка исполняемой схемы к протоколу и гипотезе — без объявления результата доказательством.</p></div>{s.researchLink?(s.researchLink.stale?chip('Связь устарела','warning'):chip('Связано','teal')):chip('Не связано')}</header>
    <div className="wf-header-fields">{field('Исследовательская программа',<select aria-label="Программа Workflow" value={s.programId} onChange={(e:any)=>this.selectProgram(e.target.value)}><option value="">Без привязки</option>{s.programs.map((x:any)=><option key={x.id} value={x.id}>{x.name}</option>)}</select>)}
    {field('Научная гипотеза',<select aria-label="Гипотеза Workflow" value={s.hypothesisId} onChange={(e:any)=>this.setState({hypothesisId:e.target.value})}><option value="">Исследование в целом</option>{s.hypotheses.map((h:any)=><option key={h.id} value={h.id}>{h.spec?.code||'H'} · {h.spec?.statement||''}</option>)}</select>)}
    <button className="btn secondary" disabled={!s.workflowId||!s.programId||s.busy} onClick={()=>this.attachResearch()}>Привязать к исследованию</button></div>
  </section>
  <div className="wf-layout">
   <section className="panel wf-canvas-panel"><header className="panel-head"><div><h3>Схема обработки</h3><p>Нажмите на блок для настройки; перетаскивайте блок за верхнюю полосу</p></div><span className="text-note">{nodes.length} / 24 узлов</span></header>
     <div className="wf-toolbox">{Object.keys(WF_KINDS).map(kind=><button key={kind} disabled={nodes.length>=24||(kind==='source'&&!this.props.datasets.length)||(kind!=='source'&&!nodes.length)} onClick={()=>this.add(kind)} className="wf-tool" title={WF_KINDS[kind]}>+ {WF_KINDS[kind]}</button>)}</div>
     <div className="wf-board-scroll"><div className="wf-board" style={{width:maxX,height:maxY}}>
       <svg width={maxX} height={maxY} className="wf-edges" aria-hidden="true"><defs><marker id="wfArrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#529388"/></marker></defs>
        {nodes.map((n:any)=>n.inputs.map((source:string,j:number)=>{const start=nodes.find((x:any)=>x.id===source);return start?<path key={n.id+'_'+j} d={'M '+(start.x+205)+' '+(start.y+50)+' C '+(start.x+230)+' '+(start.y+50)+', '+(n.x-20)+' '+(n.y+52+j*16)+', '+n.x+' '+(n.y+52+j*16)} stroke="#529388" strokeWidth="2" fill="none" markerEnd="url(#wfArrow)"/>:null;}))}
       </svg>
       {nodes.map((n:any)=>{const r=graph?.nodes?.find((x:any)=>x.node_id===n.id);return <button key={n.id} onClick={()=>this.setState({selected:n.id,previewNode:n.id})} style={{left:n.x,top:n.y}} className={'wf-node '+(s.selected===n.id?'selected':'')}>
        <span className="wf-node-handle" onMouseDown={(e:any)=>this.drag(n.id,e)}><I n={n.kind==='source'?'data':n.kind==='welch'?'analysis':'settings'} size={14}/> {WF_KINDS[n.kind]}</span>
        <strong>{n.label||n.id}</strong><small>{n.id} · {n.inputs.length?'← '+n.inputs.join(', '):'Исходные данные'}</small>
        {r?<span className="wf-node-result">{r.rows} строк · {r.columns} полей</span>:null}
       </button>;})}
       {!nodes.length?<div className="wf-board-empty">Добавьте источник, затем настройте преобразования. Ветка может выходить из любого узла.</div>:null}
     </div></div>
   </section>
   <section className="panel wf-editor"><header className="panel-head"><div><h3>Настройки узла</h3><p>Параметры применяются к выделенному блоку</p></div></header>
    {current?<div className="wf-editor-content">{this.viewField('Подпись узла',current.label,(v:string)=>this.changeNode(current.id,{label:v}))}
       {current.inputs.map((input:string,i:number)=>field('Вход '+(i+1),<select aria-label={'Вход '+(i+1)} value={input} onChange={(e:any)=>this.updateInput(current,i,e.target.value)}><option value="">Выбрать источник</option>{nodes.filter((n:any)=>n.id!==current.id&&!['welch','paired','correlation','describe','chart'].includes(n.kind)).map((n:any)=><option key={n.id} value={n.id}>{n.id} · {n.label}</option>)}</select>))}
       {this.configEditor(current)}
       <button className="btn subtle wf-delete" onClick={()=>this.remove(current.id)}><I n="close" size={16}/> Удалить узел</button>
     </div>:<div className="panel-empty">Выберите блок на схеме или добавьте новый</div>}
   </section>
  </div>
  <section className="panel wf-results"><header className="panel-head"><div><h3>Результаты и история</h3><p>В базе сохраняются сводные расчёты и происхождение, но не предпросмотр отдельных записей</p></div></header>
   {s.workflowId?<div className="wf-history"><strong>История запусков: {s.runs.length}</strong>{s.runs.slice(0,5).map((r:any)=><button type="button" className="wf-run-link" disabled={!r.integrity_ok} key={r.id} onClick={()=>this.setState({result:{...r,persisted:true},previewNode:r.nodes?.[r.nodes.length-1]?.node_id||'',lastRun:null})}>{r.created_at?.slice(0,16)} · r{r.revision} · {r.stale?'Требует пересмотра':r.integrity_ok?'Просмотреть':'Ошибка целостности'}</button>)}</div>:null}
   {graph?<div className="wf-output"><div className="wf-node-selector">{field('Узел для просмотра',<select aria-label="Результат узла" value={s.previewNode} onChange={(e:any)=>this.setState({previewNode:e.target.value})}>{graph.nodes.map((r:any)=><option key={r.node_id} value={r.node_id}>{r.node_id} · {r.label} · {r.rows} строк</option>)}</select>)}{chip(graph.persisted?'Запуск записан':'Только предпросмотр',graph.persisted?'teal':'neutral')}</div>
      {selectedReport?<div className="wf-report"><div className="metrics compact"><div className="metric"><span>Строк</span><strong>{selectedReport.rows}</strong></div><div className="metric"><span>Столбцов</span><strong>{selectedReport.columns}</strong></div>{selectedReport.removed!==undefined?<div className="metric"><span>Исключено</span><strong>{selectedReport.removed}</strong></div>:null}</div>
       {Array.isArray(selectedReport.statistics)?<div className="data-scroll"><table className="data-table"><thead><tr><th>Показатель</th><th>N</th><th>Пропуски</th><th>Среднее</th><th>SD</th><th>Медиана</th></tr></thead><tbody>{selectedReport.statistics.map((r:any)=><tr key={r.column}><td>{r.column}</td><td>{r.n}</td><td>{r.missing}</td><td>{fmt(r.mean)}</td><td>{fmt(r.sd)}</td><td>{fmt(r.median)}</td></tr>)}</tbody></table></div>:null}
       {selectedReport.statistics?.result?<div className="wf-stat"><h4>Разница средних B − A: {fmt(selectedReport.statistics.result.difference_b_minus_a)}</h4><p>95% ДИ: [{fmt(selectedReport.statistics.result.ci_low)}; {fmt(selectedReport.statistics.result.ci_high)}] · p = {pFmt(selectedReport.statistics.result.p_value)}</p><p className="text-note">Сравнение не подтверждает причинность; изучите допущения метода и структуру наблюдений.</p></div>:null}
       {selectedReport.kind==='correlation'&&selectedReport.statistics?<div className="wf-stat"><h4>Корреляция {selectedReport.statistics.method==='spearman'?'Спирмена':'Пирсона'}: {fmt(selectedReport.statistics.coefficient)}</h4><p>N = {selectedReport.statistics.n} · p = {pFmt(selectedReport.statistics.p_value)} · полных пар: {selectedReport.statistics.n}</p>{selectedReport.statistics.ci_95_approx?<p>Приближённый 95% ДИ: [{fmt(selectedReport.statistics.ci_95_approx[0])}; {fmt(selectedReport.statistics.ci_95_approx[1])}]</p>:null}{(selectedReport.statistics.warnings||[]).map((w:string,i:number)=><p key={i}>⚠ {w}</p>)}</div>:null}
       {selectedReport.chart?<div className="wf-chart" role="img" aria-label={selectedReport.chart.title}><h4>{selectedReport.chart.title}</h4><p className="text-note">{selectedReport.chart.chart_type==='histogram'?'Гистограмма':'Среднее по категориям'} · агрегированные данные, без индивидуальных записей</p><div className="wf-chart-bars">{selectedReport.chart.items.map((item:any,i:number)=>{const vals=selectedReport.chart.items.map((v:any)=>Number(v.value));const max=Math.max(1,...vals.map((v:number)=>Math.abs(v)));const mixed=vals.some((v:number)=>v<0);const barWidth=item.value===0?0:Math.max(2,Math.abs(item.value)/max*(mixed?50:100));const offset=mixed?(item.value<0?50-barWidth:50):0;return <div className="wf-chart-row" key={i}><span title={item.label}>{item.label}</span><div className={'wf-chart-track '+(mixed?'wf-zero-axis':'')}><div className="wf-chart-fill" style={{marginLeft:offset+'%',width:barWidth+'%',background:item.value<0?'#c77361':undefined}}/></div><strong>{fmt(item.value)}</strong></div>;})}</div>{selectedReport.chart.missing?<p className="text-note">Пропущенных значений: {selectedReport.chart.missing}</p>:null}</div>:null}
       {selectedReport.contract?<details className="wf-contract"><summary>Контракт данных · {selectedReport.contract.columns.length} столбцов</summary><div className="wf-contract-columns">{selectedReport.contract.columns.map((v:any)=><span key={v.name}>{v.name}: {v.type==='numeric'?'числовой':'категориальный'} · пропусков {v.missing}</span>)}</div></details>:null}
       {example?<div className="data-scroll"><table className="data-table"><thead><tr>{example.columns.map((c:string)=><th key={c}>{c}</th>)}</tr></thead><tbody>{example.rows.map((r:any,i:number)=><tr key={i}>{example.columns.map((c:string)=><td key={c}>{exactCell(r[c])}</td>)}</tr>)}</tbody></table></div>:null}
       {canPublish?<div className="wf-publish">{this.viewField('Опубликовать как отдельную таблицу',s.publishName,(v:string)=>this.setState({publishName:v}))}<button className="btn primary" disabled={s.busy} onClick={()=>this.publish()}>Сохранить новую таблицу</button></div>:null}
      </div>:null}
   </div>:<div className="panel-empty">Нажмите «Проверить и вычислить» или запустите сохранённую схему. Все ветви будут выполнены в топологическом порядке.</div>}
   {graph?.comparisons?.groups?.length?<div className="wf-comparisons"><h3>Сравнение аналитических ветвей</h3><p className="text-note">Группируются только одинаковые показатели и методы на одних и тех же исходных версиях.</p>{graph.comparisons.groups.map((g:any,i:number)=><div key={i} className="quick-comparison"><h4>{g.metric}</h4><div className="data-scroll"><table className="data-table"><thead><tr><th>Сценарий</th><th>N</th><th>Эффект или среднее</th><th>p-value</th></tr></thead><tbody>{g.scenarios.map((r:any)=><tr key={r.node_id}><td>{r.label}</td><td>{r.n??'—'}</td><td>{fmt(r.estimate)}</td><td>{r.p_value===null?'—':pFmt(r.p_value)}</td></tr>)}</tbody></table></div></div>)}<div className="note-strip"><I n="alert" size={15}/>{graph.comparisons.notice}</div></div>:null}
   <div className="note-strip"><I n="shield" size={16}/><span>Не используйте workflow для выбора наиболее выгодного p-value. Поправки на множественные сравнения и оценка смещений остаются ответственностью исследователя.</span></div>
  </section>
 </div>;}
}

/* Descriptive Statistics Studio 2.8 — selectable indicators, multifactor groups and safe reports. */
const DS_METRICS:{[key:string]:string}={n:'n',missing:'Пропусков',mean:'Среднее',median:'Медиана',mode:'Мода',sd:'SD',variance:'Дисперсия',min:'Min',max:'Max',range:'Размах',q1:'Q1',q3:'Q3',iqr:'IQR',cv:'CV, %',skewness:'Асимметрия',kurtosis:'Эксцесс',se:'SE',ci95_low:'ДИ 95%: ниж.',ci95_high:'ДИ 95%: верх.'};
const DS_BASE=['n','missing','mean','sd','median','q1','q3','min','max'];
/* Plots are built exclusively from aggregates returned by the server. */
function DescriptiveShape({result,kind}:{result:any;kind:string}){
 const box=result.box;
 if(!box)return <div className="panel-empty">Для диаграммы нет корректных числовых наблюдений.</div>;
 if(kind==='box'){
  const lo=box.min,hi=box.max,den=hi-lo||1;
  const X=(v:number)=>50+450*(v-lo)/den;
  return <div className="ds-shape"><svg viewBox="0 0 550 200" role="img" aria-label="Boxplot: квартильный интервал, медиана, усы и количество потенциальных выбросов">
   <line x1={X(box.whisker_low)} y1="94" x2={X(box.whisker_high)} y2="94" stroke="#13847b" strokeWidth="3"/>
   <line x1={X(box.whisker_low)} y1="70" x2={X(box.whisker_low)} y2="118" stroke="#13847b" strokeWidth="3"/>
   <line x1={X(box.whisker_high)} y1="70" x2={X(box.whisker_high)} y2="118" stroke="#13847b" strokeWidth="3"/>
   <rect x={X(box.q1)} y="62" width={Math.max(1,X(box.q3)-X(box.q1))} height="64" fill="#d6eee7" stroke="#13847b" strokeWidth="2" rx="3"/>
   <line x1={X(box.median)} y1="62" x2={X(box.median)} y2="126" stroke="#165a53" strokeWidth="4"/>
   <text x="50" y="158" fill="#628383" fontSize="13">min: {fmt(lo)}</text>
   <text x="500" y="158" textAnchor="end" fill="#628383" fontSize="13">max: {fmt(hi)}</text>
   <text x="275" y="30" textAnchor="middle" fontSize="14" fill="#265a56">Медиана {fmt(box.median)} · Q1–Q3 {fmt(box.q1)}–{fmt(box.q3)}</text>
  </svg><p>Усы — крайние наблюдения в пределах 1,5 IQR. Потенциальных выбросов: <strong>{box.outlier_count}</strong>. Значения отдельных наблюдений не передаются на график.</p></div>;
 }
 if(!result.density||!result.density.length)return <div className="panel-empty">Violin plot недоступен: для оценки плотности нужны несколько различающихся числовых значений.</div>;
 const data=result.density,min=data[0].value,max=data[data.length-1].value,span=max-min||1,
  maxD=Math.max(...data.map((d:any)=>d.density),1e-12);
 const Y=(v:number)=>20+(max-v)/span*220;
 const left=data.map((d:any)=>[270-140*d.density/maxD,Y(d.value)]),right=data.slice().reverse().map((d:any)=>[270+140*d.density/maxD,Y(d.value)]);
 const path='M '+[...left,...right].map(x=>x.join(',')).join(' L ')+' Z';
 return <div className="ds-shape"><svg viewBox="0 0 550 275" role="img" aria-label="Violin plot — сглаженная оценка плотности распределения">
  <line x1="270" y1="20" x2="270" y2="240" stroke="#b6d7d0" strokeWidth="2"/>
  <path d={path} fill="#79cbb6" fillOpacity=".57" stroke="#148778" strokeWidth="2"/>
  <line x1="194" x2="346" y1={Y(box.median)} y2={Y(box.median)} stroke="#1d5e56" strokeWidth="3"/>
  <text x="405" y="30" fill="#496c72" fontSize="13">max {fmt(box.max)}</text>
  <text x="405" y="245" fill="#496c72" fontSize="13">min {fmt(box.min)}</text>
  <text x="405" y={Y(box.median)-6} fill="#234f4a" fontSize="12">Медиана {fmt(box.median)}</text>
 </svg><p>Ширина фигуры отражает оценённую плотность (KDE). Сглаживание иллюстративное и не является тестом нормальности.</p></div>;
}
function DescriptiveGroupBoxes({groups,column}:{groups:any[];column:string}){
 const points=groups.map((g:any)=>({label:g.group,info:g.variables.find((v:any)=>v.column===column)})).filter((v:any)=>v.info?.box);
 if(!points.length)return <p className="text-note">Нет числовых значений в группах для построения boxplot.</p>;
 const low=Math.min(...points.map((v:any)=>v.info.box.min));const high=Math.max(...points.map((v:any)=>v.info.box.max));const range=high-low||1;
 const X=(v:number)=>12+(v-low)/range*568;
 return <div className="ds-group-boxes"><div className="ds-group-axis">Шкала: {fmt(low)} — {fmt(high)} · усы по правилу 1,5 IQR · без сырых данных</div>
 {points.map((g:any,i:number)=>{const b=g.info.box;return <div className="ds-group-box-row" key={i}>
  <span title={g.label}>{g.label}</span>
  <svg viewBox="0 0 592 40" role="img" aria-label={'Boxplot для '+g.label}>
   <line x1={X(b.whisker_low)} y1="20" x2={X(b.whisker_high)} y2="20" stroke="#328c81" strokeWidth="2"/>
   <line x1={X(b.whisker_low)} y1="10" x2={X(b.whisker_low)} y2="30" stroke="#328c81" strokeWidth="2"/>
   <line x1={X(b.whisker_high)} y1="10" x2={X(b.whisker_high)} y2="30" stroke="#328c81" strokeWidth="2"/>
   <rect x={X(b.q1)} y="6" width={Math.max(1,X(b.q3)-X(b.q1))} height="28" rx="3" fill="#bce2d9" stroke="#148b7f" strokeWidth="2"/>
   <line x1={X(b.median)} y1="6" x2={X(b.median)} y2="34" stroke="#175a53" strokeWidth="3"/>
  </svg><small>n={b.n}; выбросов: {b.outlier_count}</small></div>})}</div>;
}
class DescriptiveStudioView extends React.Component<{projectId:string;datasets:Dataset[];defaultDatasetId:string;compact?:boolean;onRequestFull?:()=>void;onResult?:(r:any)=>void},any>{
 private request=0;
 componentWillUnmount(){++this.request;}
 constructor(props:any){super(props);this.state={datasetId:props.defaultDatasetId||props.datasets[0]?.id||'',meta:null,selected:[],types:{},orders:{},orderDraft:{},groupBy:'',groupExtra:[],groupFocus:'',plotKind:'hist',bins:'auto',normality:true,result:null,focus:'',tab:'summary',showAdvanced:false,search:'',metricKeys:props.compact===undefined?DS_BASE:Object.keys(DS_METRICS),showAllColumns:false,presets:[],presetName:'',presetId:'',busy:false,error:'',notice:''};}
 componentDidMount(){if(this.state.datasetId)this.openDataset(this.state.datasetId);}
 componentDidUpdate(old:any,previous:any){if(old.projectId!==this.props.projectId&&this.props.datasets.length)this.openDataset(this.props.datasets[0].id);if(previous.result&&!this.state.result)this.props.onResult?.(null);}
 base(){return u(this.props.projectId,this.state.datasetId)+'/descriptive';}
 async task(fn:()=>Promise<any>){const token=++this.request;this.setState({busy:true,error:'',notice:''});
   try{const value=await fn();if(token!==this.request)return null;this.setState({busy:false});return value;}
   catch(e:any){if(token===this.request)this.setState({busy:false,error:e.message||String(e)});return null;}}
 async openDataset(did:string){this.setState({datasetId:did,meta:null,selected:[],types:{},orders:{},orderDraft:{},groupBy:'',groupExtra:[],groupFocus:'',plotKind:'hist',result:null,focus:'',presets:[],presetId:''});if(!did)return;
   const result=await this.task(()=>Promise.all([api(u(this.props.projectId,did)+'/descriptive/metadata'),api(u(this.props.projectId,did)+'/descriptive/presets')]));
   if(result&&this.state.datasetId===did){this.setState({meta:result[0],selected:result[0].columns.filter((x:any)=>x.selected).map((x:any)=>x.name),presets:result[1].presets});}}
 spec(){const s=this.state;return {expected_version:s.meta?.version,columns:s.selected,types:Object.fromEntries(Object.entries(s.types).map(([key,value])=>[key,value==='ordinal'?'categorical':value])),orders:Object.fromEntries(Object.entries(s.orders).filter(([key])=>s.types[key]==='ordinal'&&s.selected.includes(key))),group_by:s.groupBy?[s.groupBy,...s.groupExtra.filter((v:string)=>v&&v!==s.groupBy)].filter((v:string,i:number,a:string[])=>a.indexOf(v)===i):null,bins:s.bins==='auto'?'auto':Number(s.bins),normality:s.normality};}
 setSelection(cols:string[]){this.setState({selected:cols,result:null,focus:''});}
 changeType(name:string,kind:string){this.setState({types:{...this.state.types,[name]:kind},result:null});}
 async calculate(){if(!this.state.selected.length){this.setState({error:'Выберите хотя бы один показатель'});return;}
   const emptyOrder=this.state.selected.find((name:string)=>this.state.types[name]==='ordinal'&&!(this.state.orders[name]||[]).length);
   if(emptyOrder){this.setState({error:'Для порядковой шкалы «'+emptyOrder+'» укажите порядок категорий через запятую.'});return;}
   const base=this.base(), spec=this.spec(), name=this.props.datasets.find(d=>d.id===this.state.datasetId)?.name;
   const r=await this.task(()=>api(base+'/preview','POST',spec));
   if(r&&base===this.base()&&JSON.stringify(spec)===JSON.stringify(this.spec())){this.setState({result:r,pinned:{base,spec,name},focus:r.variables[0]?.column||'',tab:'summary',groupFocus:r.variables.find((v:any)=>v.kind==='numeric')?.column||'',notice:'Полная сводка рассчитана по всей таблице; исходные данные не изменены.'});this.props.onResult?.(r);}}
 async exportReport(kind:string){if(!this.state.result)return;
   const {base,spec}=this.state.pinned;const shown=this.state.result;
   const transferId=transferStart('Отчёт '+kind.toUpperCase(),'export');transferChange(transferId,{phase:'processing',detail:'Формирование отчёта…'});
   const payload=await this.task(()=>api(base+'/export','POST',{spec,format:kind,signature:shown.signature}));
   if(!payload||this.state.result!==shown){transferChange(transferId,{phase:'failed',detail:'Отчёт не получен или исходный результат изменился.'});return;}
   try{const raw=atob(payload.data_base64);const bytes=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
   handoffFile(new Blob([bytes],{type:payload.mime}),payload.filename,transferId);}catch(e){transferChange(transferId,{phase:'failed',detail:String(e)});this.setState({error:String(e)});return;}
   this.setState({notice:'Отчёт '+kind.toUpperCase()+' сформирован из текущей закреплённой версии данных.'});
 }
 async savePreset(){const name=this.state.presetName.trim();if(!name){this.setState({error:'Введите название набора показателей'});return;}
   const r=await this.task(()=>api(this.base()+'/presets','POST',{name,spec:this.spec()}));if(r){const all=await api(this.base()+'/presets');this.setState({presets:all.presets,presetId:r.id,presetName:'',notice:'Набор показателей сохранён.'});}}
 async removePreset(){const id=this.state.presetId;if(!id)return;
   const r=await this.task(()=>api(this.base()+'/presets/'+encodeURIComponent(id),'DELETE'));if(r){const all=await api(this.base()+'/presets');this.setState({presets:all.presets,presetId:'',notice:'Набор удалён.'});}}
 loadPreset(id:string){const p=this.state.presets.find((x:any)=>x.id===id);if(!p)return;
   const allowed=this.state.meta.columns.map((c:any)=>c.name);
   this.setState({presetId:id,selected:(p.spec.columns||[]).filter((x:string)=>allowed.includes(x)),types:{...(p.spec.types||{}),...Object.fromEntries(Object.keys(p.spec.orders||{}).map(k=>[k,'ordinal']))},orders:p.spec.orders||{},orderDraft:{},groupBy:allowed.includes(Array.isArray(p.spec.group_by)?p.spec.group_by[0]:p.spec.group_by)?(Array.isArray(p.spec.group_by)?p.spec.group_by[0]:p.spec.group_by):'',groupExtra:(Array.isArray(p.spec.group_by)?p.spec.group_by.slice(1):[]).filter((v:string)=>allowed.includes(v)),bins:p.spec.bins||'auto',normality:p.spec.normality!==false,result:null,notice:'Набор загружен. Нажмите «Рассчитать», чтобы проверить текущую версию данных.'});}
 exportCsv(){const r=this.state.result;if(!r)return;const keys=this.state.metricKeys;
   const csvCell=(v:any)=>{let t=v===null||v===undefined?'':String(v);if(typeof v==='string'&&/^[=+@\-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
   const lines=[['Показатель','Шкала',...keys.map((k:string)=>DS_METRICS[k])]];
   r.variables.forEach((v:any)=>{const m=v.kind==='numeric'?v.result.metrics:{};lines.push([v.column,v.kind,...keys.map((k:string)=>k==='n'?v.result.n:k==='missing'?v.result.missing:(m[k]??''))]);});
   const csv='\ufeff'+lines.map(row=>row.map(csvCell).join(';')).join('\r\n');handoffFile(new Blob([csv],{type:'text/csv;charset=utf-8'}),'statobr_descriptive_v'+r.dataset_version+'.csv');}
 render(){const s=this.state,m=s.meta,r=s.result;const compact=this.props.compact===true;
  const visibleColumns=m?m.columns.filter((x:any)=>x.name.toLowerCase().includes(s.search.toLowerCase())):[];
  const limitedColumns=compact&&!s.search&&!s.showAllColumns?visibleColumns.slice(0,7):visibleColumns;
  const summaryKeys=compact?['n','missing','mean','sd','median']:s.metricKeys;
  const activeTab=compact&&['distribution','groups'].includes(s.tab)?'summary':s.tab;
  return <div className={'ds-page '+(compact?'ds-compact':'ds-detailed')}>
   {!this.props.onResult?<section className="ds-hero"><div><span className="eyebrow">DESCRIPTIVE STATISTICS STUDIO</span><h2>Описать всю таблицу за один расчёт</h2><p>По умолчанию выбраны все подходящие показатели. Можно собрать собственный набор, изменить шкалы или разбить выборку на группы.</p></div><div className="ds-hero-metric"><strong>{m?m.rows:'—'}</strong><span>записей в таблице</span></div></section>:null}
   <section className="panel ds-controls"><header className="panel-head"><div><h3>{this.props.onResult?'Выберите показатели':'1. Выберите данные и показатели'}</h3><p>Система автоматически предлагает шкалы, но окончательное решение за вами.</p></div></header>
    <div className="ds-pick-row">{!this.props.onResult?field('Таблица',<select aria-label="Таблица описательной статистики" value={s.datasetId} onChange={(e:any)=>this.openDataset(e.target.value)}>{this.props.datasets.map((d:any)=><option key={d.id} value={d.id}>{d.name} · версия {d.current_version}</option>)}</select>):null}
      {field('Сохранённый набор показателей',<select aria-label="Набор показателей" value={s.presetId} onChange={(e:any)=>this.loadPreset(e.target.value)}><option value="">Все / текущий выбор</option>{s.presets.map((x:any)=><option key={x.id} value={x.id}>{x.name}</option>)}</select>)}
      {s.presetId?<button className="btn subtle ds-delete" onClick={()=>this.removePreset()} disabled={s.busy}>Удалить набор</button>:null}
    </div>
    {m?<div className="ds-select-top"><strong>Показатели: {s.selected.length} из {m.columns.length}</strong><div><button className="link-btn" onClick={()=>this.setSelection(m.columns.filter((x:any)=>x.kind!=='identifier').map((x:any)=>x.name))}>Все подходящие</button><button className="link-btn" onClick={()=>this.setSelection(m.columns.filter((x:any)=>x.kind==='numeric').map((x:any)=>x.name))}>Только количественные</button><button className="link-btn" onClick={()=>this.setSelection(m.columns.filter((x:any)=>x.kind==='categorical').map((x:any)=>x.name))}>Только категории</button><button className="link-btn" onClick={()=>this.setSelection([])}>Снять выбор</button></div></div>:null}
    <input className="ds-search" aria-label="Поиск показателя" placeholder="Найти показатель по названию…" value={s.search} onChange={(e:any)=>this.setState({search:e.target.value})}/>
    {m?<div className="ds-column-list">{limitedColumns.map((x:any)=>{
      const selected=s.selected.includes(x.name);const kind=s.types[x.name]||x.kind;return <div className={'ds-column '+(selected?'chosen':'')} key={x.name}>
        <label title={x.warning||''}><input type="checkbox" checked={selected} onChange={(e:any)=>this.setSelection(e.target.checked?[...s.selected,x.name]:s.selected.filter((v:string)=>v!==x.name))}/><span className="ds-column-title"><strong>{x.label}</strong><small>{x.name!==x.label?x.name+' · ':''}{x.missing} пропусков · {x.unique} уникальных</small></span></label>
        <select aria-label={'Шкала '+x.name} value={kind} onChange={(e:any)=>this.changeType(x.name,e.target.value)}><option value="numeric">Числовой</option><option value="categorical">Категории</option><option value="ordinal">Порядковая</option>{x.kind==='identifier'?<option value="identifier">Идентификатор</option>:null}</select>
      {kind==='ordinal'&&selected?<input className="ds-order-input" aria-label={'Порядок категорий '+x.name} placeholder="Порядок: низкий, средний, высокий" value={s.orderDraft[x.name]??(s.orders[x.name]||[]).join(', ')} onChange={(e:any)=>this.setState({orderDraft:{...s.orderDraft,[x.name]:e.target.value},orders:{...s.orders,[x.name]:e.target.value.split(',').map((v:string)=>v.trim()).filter(Boolean)},result:null})}/>:null}</div>})}</div>:<div className="panel-empty">Выберите таблицу для анализа.</div>}
    {compact&&!s.search&&visibleColumns.length>7?<button type="button" className="link-btn ds-show-columns" onClick={()=>this.setState({showAllColumns:!s.showAllColumns})}>{s.showAllColumns?'Свернуть список':`Показать все ${visibleColumns.length} показателей`}</button>:null}
    <div className="ds-pick-row ds-after-selection">{field('Разделить данные по группам (необязательно)',<select aria-label="Группировать описательную статистику" value={s.groupBy} onChange={(e:any)=>this.setState({groupBy:e.target.value,groupExtra:[],result:null})}><option value="">Без группировки — вся таблица</option>{m?.columns.filter((x:any)=>x.unique>=1&&x.unique<=16).map((x:any)=><option key={x.name} value={x.name}>{x.name}</option>)}</select>,'Например, регион, экспериментальная группа или период.')}
      {s.groupBy?field('Дополнительная группировка (необязательно)',<select aria-label="Дополнительный признак группировки" value={s.groupExtra[0]||''} onChange={(e:any)=>this.setState({groupExtra:e.target.value?[e.target.value]:[],result:null})}><option value="">Только один признак</option>{m?.columns.filter((x:any)=>x.name!==s.groupBy&&x.unique>=1&&x.unique<=16).map((x:any)=><option value={x.name} key={x.name}>{x.name}</option>)}</select>,'Вместе с первым признаком, например регион × период. Максимум 24 сочетания.') :null}
      {s.groupBy&&s.groupExtra[0]?field('Третий признак (по желанию)',<select aria-label="Третий признак группировки" value={s.groupExtra[1]||''} onChange={(e:any)=>this.setState({groupExtra:e.target.value?[s.groupExtra[0],e.target.value]:[s.groupExtra[0]],result:null})}><option value="">Не добавлять</option>{m?.columns.filter((x:any)=>x.name!==s.groupBy&&x.name!==s.groupExtra[0]&&x.unique>=1&&x.unique<=16).map((x:any)=><option value={x.name} key={x.name}>{x.name}</option>)}</select>,'До трёх признаков; не более 24 непустых сочетаний.') :null}
      <label className="ds-check"><input type="checkbox" checked={s.normality} onChange={(e:any)=>this.setState({normality:e.target.checked,result:null})}/> Проверять нормальность количественных показателей</label></div>
    {!compact?<details className="ds-details"><summary>Дополнительные настройки</summary><div className="ds-pick-row">{field('Интервалы гистограммы',<select aria-label="Интервалы гистограммы" value={s.bins} onChange={(e:any)=>this.setState({bins:e.target.value,result:null})}><option value="auto">Автоматически</option>{[5,8,10,12,16,20,30,40].map(i=><option key={i} value={i}>{i}</option>)}</select>)}<div className="ds-metric-toggle"><strong>Столбцы итоговой сводки</strong><div>{Object.keys(DS_METRICS).map(k=><label key={k}><input type="checkbox" checked={s.metricKeys.includes(k)} onChange={(e:any)=>this.setState({metricKeys:e.target.checked?[...s.metricKeys,k]:s.metricKeys.filter((v:string)=>v!==k)})}/>{DS_METRICS[k]}</label>)}</div></div></div></details>:null}
    <div className="ds-actions"><button className="btn primary" disabled={!m||!s.selected.length||s.busy} onClick={()=>this.calculate()}>{s.busy?'Вычисляем…':'Рассчитать описательную статистику'}</button><span>{m?`Все ${m.rows} строк · выбранные показатели: ${s.selected.length}`:''}</span></div>
    {s.error?<div className="toast error" role="alert">{s.error}</div>:null}{s.notice?<div className="note-strip"><I n="check"/> {s.notice}</div>:null}
   </section>
   {r?<div className="ds-results" data-testid="descriptive-results">
     <section className="ds-results-top"><div><span className="eyebrow">{s.pinned?.name} · ВЕРСИЯ {r.dataset_version}</span><h2>{r.variables.length} показателей описаны</h2><p>{r.rows} строк в таблице · {r.variables.filter((v:any)=>v.kind==='numeric').length} количественных · {r.variables.filter((v:any)=>v.kind==='categorical').length} категориальных</p></div><div className="ds-export-actions"><button className="btn secondary" onClick={()=>this.exportCsv()}>CSV</button><button className="btn secondary" disabled={s.busy} onClick={()=>this.exportReport('docx')}>Отчёт Word</button><button className="btn secondary" disabled={s.busy} onClick={()=>this.exportReport('pdf')}>Отчёт PDF</button></div></section>
     {r.warnings.map((x:string,i:number)=><div className="stat-issue" key={i}><I n="alert"/>{x}</div>)}
     <div className="ds-result-tabs">{(compact?[['summary','Сводная таблица'],['interpretation','Выводы']]:[['summary','Сводная таблица'],['distribution','Распределения'],['groups','По группам'],['interpretation','Описание результатов']]).map((x:any)=><button key={x[0]} className={activeTab===x[0]?'active':''} onClick={()=>this.setState({tab:x[0]})}>{x[1]}</button>)}</div>
     {activeTab==='summary'?<section className="panel ds-summary"><div className="data-scroll"><table className="data-table striped"><thead><tr><th>Показатель</th><th>Тип</th>{summaryKeys.map((k:string)=><th key={k}>{DS_METRICS[k]}</th>)}</tr></thead><tbody>{r.variables.map((x:any)=><tr key={x.column}><td><button className="link-btn" onClick={()=>{if(compact)this.props.onRequestFull?.();this.setState({tab:'distribution',focus:x.column});}}>{x.label}</button></td><td>{x.kind==='numeric'?'Число':'Категории'}</td>{summaryKeys.map((k:string)=><td key={k}>{fmt(k==='n'?x.result.n:k==='missing'?x.result.missing:x.kind==='numeric'?x.result.metrics[k]:null)}</td>)}</tr>)}</tbody></table></div><p className="text-note">{compact?'Нажмите на название показателя, чтобы открыть его распределение и подробные параметры. ':'Для категорий отдельная таблица частот находится на вкладке «Распределения». '}Пустые клетки означают неприменимый показатель, а не нулевое значение.</p></section>:null}
     {activeTab==='distribution'?<section className="panel ds-distribution">{field('Подробнее о показателе',<select aria-label="Показатель для распределения" value={s.focus} onChange={(e:any)=>this.setState({focus:e.target.value})}>{r.variables.map((x:any)=><option key={x.column} value={x.column}>{x.label}</option>)}</select>)}
        {r.variables.filter((x:any)=>x.column===s.focus).map((x:any)=><div key={x.column}><div className="ds-focus-title"><h3>{x.label} {x.unit?'('+x.unit+')':''}</h3><span>{x.result.n} корректных · {x.result.missing} пропусков</span></div>
         {x.kind==='numeric'?<div><div className="ds-plot-select"><strong>Тип диаграммы</strong><select aria-label="Вид распределения" value={s.plotKind} onChange={(e:any)=>this.setState({plotKind:e.target.value})}><option value="hist">Гистограмма и Q–Q</option><option value="box">Boxplot — квартили и выбросы</option><option value="violin">Violin — форма распределения</option></select></div>
         <div className="ds-plot-grid"><div>{s.plotKind==='hist'?<div><strong>Распределение по интервалам</strong><div className="ds-bars">{x.result.distribution.map((b:any,i:number)=>{const max=Math.max(1,...x.result.distribution.map((a:any)=>a.n));return <div key={i} className="ds-bar" title={`${fmt(b.left)}–${fmt(b.right)}: ${b.n} (${fmt(b.percent)}%)`}><div style={{height:Math.max(2,135*b.n/max)+'px'}}/><span>{i===0||i===x.result.distribution.length-1?fmt(b.left):''}</span></div>})}</div><p className="text-note">Высота — число наблюдений. Наведите курсор для границ и процентов интервала.</p>
         {x.result.qq.length?<div className="ds-qq"><strong>Q–Q: фактические и теоретические квантили</strong><svg viewBox="0 0 340 190" role="img" aria-label="Q-Q plot для оценки отклонений от нормального распределения"><line x1="38" x2="318" y1="160" y2="160" stroke="#aac7c2"/><line x1="38" x2="38" y1="14" y2="160" stroke="#aac7c2"/>{x.result.qq.map((pt:any,i:number)=>{const qq=x.result.qq;const lo=qq[0].observed,hi=qq[qq.length-1].observed;const xmax=qq[qq.length-1].theoretical,xmin=qq[0].theoretical;return <circle key={i} cx={38+280*(pt.theoretical-xmin)/(xmax-xmin)} cy={160-146*(pt.observed-lo)/(hi-lo||1)} r="3" fill="#168a7f" opacity=".72"/>})}</svg><small>Линейное расположение точек совместимо с нормальной формой, но само по себе ничего не доказывает.</small></div>:null}</div>:<DescriptiveShape result={x.result} kind={s.plotKind}/>}</div>
         <div><strong>Нормальность и параметры</strong><div className="ds-figures">{['mean','median','sd','q1','q3','iqr','skewness','kurtosis','cv'].map(k=><div key={k}><small>{DS_METRICS[k]}</small><strong>{fmt(x.result.metrics[k])}</strong></div>)}</div>
         {x.result.normality?<div className="ds-normality"><strong>{x.result.normality.method||'Проверка нормальности недоступна'}</strong><span>Статистика: {fmt(x.result.normality.statistic)} · p: {pFmt(x.result.normality.p_value)}</span><p>{x.result.normality.conclusion}</p></div>:null}</div></div></div>:<div className="ds-frequency"><h3>Таблица частот</h3><div className="ds-category-bars">{x.result.frequencies.slice(0,12).map((v:any,i:number)=>{const mx=Math.max(1,...x.result.frequencies.map((a:any)=>a.n));return <div key={i}><span title={v.category}>{v.category}</span><div><div style={{width:100*v.n/mx+'%'}}/></div><strong>{v.n} · {fmt(v.valid_percent)}%</strong></div>})}</div><div className="data-scroll"><table className="data-table striped"><thead><tr><th>Категория</th><th>Частота</th><th>% от всех</th><th>Valid %</th><th>Накопл. %</th></tr></thead><tbody>{x.result.frequencies.map((v:any,i:number)=><tr key={i}><td>{v.category}</td><td>{v.n}</td><td>{fmt(v.percent)}</td><td>{fmt(v.valid_percent)}</td><td>{fmt(v.cumulative_percent)}</td></tr>)}</tbody></table></div></div>}
         {x.result.warnings.map((w:string,i:number)=><p className="research-warning" key={i}>{w}</p>)}
        </div>)}</section>:null}
     {activeTab==='groups'?<section className="panel">{r.groups.length?<div><p className="text-note">Описательные характеристики представлены отдельно для каждой группы. Статистическая значимость различий здесь не оценивается.</p>{r.variables.some((v:any)=>v.kind==='numeric')?<div className="ds-group-charts"><h3>Boxplot по группам</h3><p className="text-note">Сопоставление распределений, без проверки значимости различий.</p>{field('Выбрать показатель для сравнения',<select aria-label="Показатель для группового boxplot" value={s.groupFocus||r.variables.find((v:any)=>v.kind==='numeric')?.column} onChange={(e:any)=>this.setState({groupFocus:e.target.value})}>{r.variables.filter((v:any)=>v.kind==='numeric').map((v:any)=><option key={v.column} value={v.column}>{v.label}</option>)}</select>)}<DescriptiveGroupBoxes groups={r.groups} column={s.groupFocus||r.variables.find((v:any)=>v.kind==='numeric')?.column}/></div>:null}<div className="data-scroll"><table className="data-table striped"><thead><tr><th>Группа</th><th>Показатель</th><th>n</th><th>Пропуски</th><th>Среднее</th><th>SD</th><th>Медиана</th><th>Q1</th><th>Q3</th></tr></thead><tbody>{r.groups.map((g:any)=>g.variables.map((v:any)=><tr key={g.group+'|'+v.column}><td>{g.group}</td><td>{v.column}</td><td>{v.n}</td><td>{v.missing}</td>{['mean','sd','median','q1','q3'].map(k=><td key={k}>{fmt(v.kind==='numeric'?v.metrics[k]:null)}</td>)}</tr>))}</tbody></table></div>{r.groups.some((g:any)=>g.variables.some((v:any)=>v.kind==='categorical'))?<div className="ds-group-categories"><h3>Частоты категорий по группам</h3><div className="data-scroll"><table className="data-table striped"><thead><tr><th>Группа</th><th>Показатель</th><th>Категория</th><th>n</th><th>Valid %</th></tr></thead><tbody>{r.groups.flatMap((g:any)=>g.variables.filter((v:any)=>v.kind==='categorical').flatMap((v:any)=>v.frequencies.map((f:any)=>({group:g.group,column:v.column,...f})))).slice(0,1200).map((v:any,i:number)=><tr key={i}><td>{v.group}</td><td>{v.column}</td><td>{v.category}</td><td>{v.n}</td><td>{fmt(v.valid_percent)}</td></tr>)}</tbody></table></div><p className="text-note">Для удобства показаны первые 1200 строк групповых частот. Проценты рассчитываются среди заполненных значений в каждой группе.</p></div>:null}</div>:<div className="panel-empty">Группировка не выбрана. Вернитесь к настройкам и укажите, например, регион или экспериментальную группу.</div>}</section>:null}
     {activeTab==='interpretation'?<section className="panel ds-prose"><p className="text-note">Текст строится по вычисленным значениям без свободной генерации причинных или диагностических утверждений.</p>{r.variables.map((v:any)=><p key={v.column}>{v.interpretation}</p>)}<div className="note-strip"><I n="alert"/> {r.notice}</div></section>:null}
     {!compact?<section className="panel ds-preset"><h3>Сохранить выбранную группу показателей</h3><p className="text-note">Можно повторно использовать этот набор и настройки на следующих версиях данной таблицы.</p><div className="ds-save-row"><input aria-label="Название набора показателей" placeholder="Например: Основные характеристики" value={s.presetName} onChange={(e:any)=>this.setState({presetName:e.target.value})}/><button className="btn secondary" disabled={s.busy} onClick={()=>this.savePreset()}>Сохранить набор</button></div></section>:null}
   </div>:null}
  </div>;
 }
}

// Fault isolation for the offline React 16 UI. Without an error boundary, a render
// exception in any section unmounts #root and leaves the user with a blank page.
interface ScreenGuardProps {renderContent:()=>any;onBack:()=>void;key?:any}
interface ScreenGuardState {failed:boolean;message:string;attempt:number}
class ScreenContents extends React.Component<{renderContent:()=>any;key?:any},{}>{
 render(){return this.props.renderContent();}
}
class ScreenGuard extends React.Component<ScreenGuardProps,ScreenGuardState>{
 constructor(props:ScreenGuardProps){super(props);this.state={failed:false,message:'',attempt:0};}
 componentDidCatch(error:any,info:any){
  // Do not include source dataset values or stack traces in the user-facing panel.
  console.error('[Stat_obr] Render error in section',error,info);
  this.setState({failed:true,message:error?.name==='TypeError'?'Ошибка обработки данных интерфейсом.':
   'Ошибка отображения раздела.',attempt:this.state.attempt});
 }
 render(){if(this.state.failed)return <div className="ui-crash-panel" role="alert" data-testid="ui-screen-recovery">
  <div className="ui-crash-sign">!</div><div className="ui-crash-copy">
  <h2>Не удалось отобразить этот раздел</h2>
  <p>В интерфейсе произошла ошибка. Проект и сохранённые версии таблиц не удалены. Можно повторить открытие раздела или вернуться к обзору.</p>
  <small>{this.state.message} Если проблема повторяется, сообщите название раздела и действие перед ошибкой.</small>
  <div className="ui-crash-buttons"><button className="btn primary" onClick={()=>this.setState(s=>({failed:false,message:'',attempt:s.attempt+1}))}>Повторить открытие</button>
  <button className="btn secondary" onClick={()=>this.props.onBack()}>Вернуться к обзору</button></div></div></div>;
  return <ScreenContents key={this.state.attempt} renderContent={this.props.renderContent}/>;
 }
}
class RootGuard extends React.Component<{children?:any}, {failed:boolean}>{
 constructor(props:{children?:any}){super(props);this.state={failed:false};}
 componentDidCatch(error:any,info:any){console.error('[Stat_obr] Application error',error,info);this.setState({failed:true});}
 render(){if(this.state.failed)return <div className="ui-crash-root"><div className="ui-crash-panel" role="alert" data-testid="ui-root-recovery">
  <div className="ui-crash-sign">!</div><div className="ui-crash-copy"><h2>Stat_obr столкнулась с ошибкой интерфейса</h2>
  <p>Вместо пустого окна отображается безопасная страница восстановления. Уже сохранённые проекты и версии данных остаются на диске.</p>
  <p>Обновите страницу. Если ошибка повторяется, сообщите, после какой кнопки она появилась.</p>
  <div className="ui-crash-buttons"><button className="btn primary" onClick={()=>window.location.reload()}>Перезагрузить интерфейс</button></div></div></div></div>;
 return this.props.children;}
}
interface ImportOptions {separator:string;decimal:string;sheet:string;text_columns:string[];missing:string[]}
async function sendImport(url:string,file:File,options:ImportOptions){
 const params=new URLSearchParams({separator:options.separator,decimal:options.decimal,sheet:options.sheet,
   text_columns:JSON.stringify(options.text_columns),missing:JSON.stringify(options.missing)});
 const form=new FormData();form.append('file',file);
 const id=transferStart(file.name,url.includes('/preview')?'preview':'import',file.size);
 return new Promise<any>((resolve,reject)=>{const xhr=new XMLHttpRequest();const started=performance.now();xhr.open('POST',url+'?'+params);if(cloudBinding)xhr.setRequestHeader('X-Statobr-Page',cloudBinding);xhr.upload.onprogress=e=>transferChange(id,{received:e.loaded,total:e.lengthComputable?e.total:null,rate:Math.round(e.loaded/Math.max(.001,(performance.now()-started)/1000))});xhr.upload.onload=()=>transferChange(id,{phase:'processing',detail:'Файл передан серверу. Обработка…'});const fail=(message:string)=>{transferChange(id,{phase:'failed',detail:message});reject(new Error(message));};xhr.onerror=()=>fail('Ошибка соединения');xhr.onabort=()=>fail('Передача прервана');xhr.onload=()=>{try{const result=JSON.parse(xhr.responseText);if(xhr.status<200||xhr.status>=300){fail(String(result.detail||'Не удалось прочитать файл.'));return;}transferChange(id,{phase:'success',detail:url.includes('/preview')?'Предпросмотр готов; импорт ещё не подтверждён.':'Импорт завершён.'});resolve(result);}catch(e){fail(String(e));}};xhr.send(form);});
}
class ImportDialog extends React.Component<{file:File;first:boolean;onClose:()=>void;onImport:(options:ImportOptions,name:string)=>Promise<void>},any>{
 private revision=0;
 constructor(props:any){super(props);this.state={options:{separator:'auto',decimal:'auto',sheet:'',text_columns:[],missing:[]},name:props.file.name.replace(/\.[^.]+$/,''),preview:null,error:'',loading:true,saving:false,missingDraft:''};}
 componentDidMount(){this.refresh({});}
 componentWillUnmount(){++this.revision;}
 async refresh(change:Partial<ImportOptions>){
   const revision=++this.revision, options={...this.state.options,...change};
   this.setState({options,loading:true,preview:null,error:''});
   try{const preview=await sendImport('/api/import/preview',this.props.file,options);
     if(revision===this.revision)this.setState({preview,loading:false,sheets:preview.sheets});
   }catch(e:any){if(revision===this.revision)this.setState({loading:false,error:e.message});}
 }
 async confirm(){if(this.state.saving||!this.state.preview)return;this.setState({saving:true,error:''});
   try{await this.props.onImport(this.state.options,this.state.name.trim());}
   catch(e:any){this.setState({saving:false,error:e.message});}
 }
 render(){const s=this.state,p=s.preview,o=s.options,isCsv=/\.csv$/i.test(this.props.file.name);
   return <div className="modal-backdrop"><section className="modal import-dialog" role="dialog" aria-modal="true" aria-label="Проверить таблицу">
   <h2>Проверить таблицу</h2><p>{this.props.file.name}</p>{cloudBinding?<p className="note-strip">Файл передаётся на сервер уже для предпросмотра. Только синтетические данные.</p>:null}
   <fieldset disabled={s.saving}>
   {this.props.first?field('Название проекта',<input value={s.name} onChange={(e:any)=>this.setState({name:e.target.value})}/>):null}
   <div className="import-options">{isCsv?field('Разделитель CSV',<select value={o.separator} onChange={(e:any)=>this.refresh({separator:e.target.value})}>{[['auto','Автоматически'],[';','Точка с запятой'],[',','Запятая'],['\t','Табуляция'],['|','Вертикальная черта']].map(([v,t])=><option key={v} value={v}>{t}</option>)}</select>):null}
   {isCsv?field('Десятичный знак',<select value={o.decimal} onChange={(e:any)=>this.refresh({decimal:e.target.value})}><option value="auto">Автоматически</option><option value=",">Запятая</option><option value=".">Точка</option></select>):null}
   {s.sheets?.length?field('Лист Excel',<select value={o.sheet||s.sheets[0]} onChange={(e:any)=>this.refresh({sheet:e.target.value,text_columns:[]})}>{s.sheets.map((v:string)=><option key={v}>{v}</option>)}</select>):null}
   </div>
   <details><summary>Текстовые коды и пропуски</summary><p>Пустые ячейки считаются пропусками. Обозначения NA и NULL по умолчанию сохраняются.</p>
   {field('Дополнительные обозначения пропусков через точку с запятой',<input value={s.missingDraft} onChange={(e:any)=>{const v=e.target.value;this.setState({missingDraft:v});this.refresh({missing:v.split(';').map((x:string)=>x.trim()).filter(Boolean)});}}/>)}
   {p?<div>Сохранять как текст<div className="import-options">{p.columns.map((c:string)=><label key={c}><input type="checkbox" checked={o.text_columns.includes(c)} onChange={(e:any)=>this.refresh({text_columns:e.target.checked?[...o.text_columns,c]:o.text_columns.filter((v:string)=>v!==c)})}/> {c}</label>)}</div></div>:null}</details>
   {p&&!p.total?<p>На этом листе нет строк данных. Выберите другой лист.</p>:null}
   {s.error?<p role="alert" className="stat-issue critical">{s.error}</p>:null}
   {s.loading?<p role="status">Читаем таблицу…</p>:null}
   {p?<div><p>Всего строк: {p.total}. Предпросмотр: {p.rows.length}.</p><div className="data-scroll"><table className="data-table"><thead><tr>{p.columns.map((c:string)=><th key={c}>{c}<small>{/int|float/i.test(p.dtypes[c])?'Число':/date/i.test(p.dtypes[c])?'Дата':'Текст / категория'} · пропусков {p.missing[c]}</small></th>)}</tr></thead><tbody>{p.rows.map((r:any,i:number)=><tr key={i}>{p.columns.map((c:string)=><td key={c}>{r[c]==null?'—':String(r[c])}</td>)}</tr>)}</tbody></table></div></div>:null}
   <div className="form-actions"><button className="btn primary" disabled={!p?.total||(this.props.first&&!s.name.trim())} onClick={()=>this.confirm()}>Подтвердить импорт</button><button className="btn secondary" onClick={this.props.onClose}>Отмена</button></div>
   </fieldset></section></div>;
 }
}
function transferDetailedDefault(){try{return uiLocalStorage.getItem('statobr-transfer-detail')!=='compact';}catch{return true;}}
const updateStages=[['resolve','Проверка релиза'],['download','Скачивание'],['verify','Контроль SHA-256'],['extract','Подготовка файлов'],['backup','Резервная копия'],['dependencies','Зависимости'],['preflight','Проверка сборки'],['activate','Переключение']];
function PathLine({label,value}:{label:string;value:any}){return value?<div className="transfer-path"><span>{label}</span><code>{String(value)}</code><button className="btn secondary" onClick={()=>navigator.clipboard?.writeText(String(value)).catch(()=>{})} title="Копировать путь">Копировать</button></div>:null;}
function transferPercent(received:any,total:any){return typeof total==='number'&&total>0?' · '+Math.min(100,Math.floor((Number(received)||0)/total*100))+'%':'';}
function TransferBar({received,total,active}:{received:number;total:number|null;active:boolean}){const known=typeof total==='number'&&total>0;const percent=known?Math.min(100,Math.round(received/total!*100)):0;return <div className={'transfer-progress '+(!known&&active?'indeterminate':'')} role="progressbar" aria-label="Передача файла" aria-valuenow={known?percent:undefined} aria-valuemin={0} aria-valuemax={100}><div style={{width:known?percent+'%':active?'35%':'0%'}}/></div>;}
function UpdateReceipt({item,detailed=true}:{item:any;detailed?:boolean;key?:any}){if(!item)return null;const counts=item.changes?.counts;const stage=updateStages.findIndex(v=>v[0]===item.stage);const finished=item.phase==='success';const active=item.phase==='updating';return <div className="transfer-receipt"><div className="transfer-receipt-head"><div><strong>{item.from?.tag||'Обновление'} → {item.installed?.tag||item.target||'—'}</strong><small>{item.message}</small></div>{chip(finished?'Установлено':item.phase==='failed'?'Ошибка':active?'Выполняется':item.phase||'—',finished?'good':item.phase==='failed'?'bad':'neutral')}</div>{active?<div className="transfer-stages">{updateStages.map((v,i)=><div key={v[0]} className={i===stage?'active':i<stage?'done':''}><span>{i<stage?'✓':String(i+1)}</span>{v[1]}</div>)}</div>:null}{Object.entries(item.transfers||{}).map(([name,x]:[string,any])=><div key={name} className="transfer-file"><div><strong>{name}</strong><span>{transferBytes(x.received)} / {transferBytes(x.total)}{transferPercent(x.received,x.total)}{x.bytes_per_second?' · '+transferBytes(x.bytes_per_second)+'/с':''}</span></div><TransferBar received={x.received} total={x.total} active={active&&item.asset===name&&item.stage==='download'}/></div>)}{item.mode||item.elapsed_seconds!==undefined?<p className="text-note">{item.mode==='delta'?'Дифференциальный пакет':item.mode==='full'?'Полный архив':item.mode==='rollback'?'Откат':'Операция'} · {Math.round(item.elapsed_seconds||0)} с{item.started_at?' · '+new Date(item.started_at*1000).toLocaleString('ru-RU'):''}</p>:null}{item.fallback_reason?<p className="text-note">Причина загрузки полного архива: {item.fallback_reason}</p>:null}{counts?<div className="transfer-counts">{[['added','Добавлено'],['modified','Изменено'],['removed','Удалено из новой сборки'],['unchanged','Без изменений']].map(([k,label])=><div key={k}><b>{counts[k]}</b><small>{label}</small></div>)}</div>:null}{detailed?<div style={{display:'contents'}}><PathLine label="Предыдущая сборка" value={item.source_path}/><PathLine label="Путь сборки" value={item.active_path}/><PathLine label="Резервная копия" value={item.backup_path}/><PathLine label="Исследования целевой сборки" value={item.data_path}/>{item.notes?<details><summary>Описание релиза</summary><pre className="transfer-notes">{item.notes}</pre></details>:null}{item.changes?.files?.length?<details><summary>Изменённые файлы ({item.changes.files.length})</summary><div className="transfer-file-list">{item.changes.files.map((v:any)=><div key={v.path}><span className={'transfer-kind '+v.kind}>{({added:'+',modified:'~',removed:'−'} as any)[v.kind]}</span><code title={(v.before_sha256||'—')+' → '+(v.after_sha256||'—')}>{v.path}</code><small>{transferBytes(v.before_bytes)} → {transferBytes(v.after_bytes)}</small></div>)}</div></details>:null}<button className="btn secondary" onClick={()=>handoffFile(new Blob([JSON.stringify(item,null,2)],{type:'application/json'}),'statobr-update-'+(item.id||'receipt')+'.json')}>Сохранить квитанцию JSON</button>{item.events?.length?<details><summary>Журнал этапов ({item.events.length})</summary>{item.events.map((v:any,i:number)=><p className="transfer-event" key={i}>{new Date(v.at*1000).toLocaleTimeString('ru-RU')} · {v.message}</p>)}</details>:null}</div>:null}{item.release_url?<a href={item.release_url} target="_blank" rel="noreferrer">Страница релиза GitHub</a>:null}</div>;}
class UpdatePanel extends React.Component<{},any> {
 state={current:'',tag:'',branch:'main',preview:false,channelsEnabled:false,progressEnabled:false,progressToken:'',enabled:false,hidden:false,busy:false,message:'',channels:[] as any[],selected:'',latest:'',available:false,notes:'',sizes:{} as any,installation:null as any,receipt:null as any,receipts:[] as any[],transfers:transferEntries,tab:cloudBinding?'files':'updates',open:false,detailed:transferDetailedDefault()};
 private timer:number|undefined; private transferListener=()=>this.setState({transfers:transferEntries});
 async refreshStatus(){const r=await api('/api/updates/status');this.setState({current:r.version,tag:r.tag||'v'+r.version,branch:r.branch||'main',preview:r.preview,channelsEnabled:r.channels_enabled,progressEnabled:r.progress_enabled,progressToken:r.progress_token||'',enabled:r.enabled,hidden:r.hidden,installation:r.installation,receipt:r.status,receipts:r.receipts||[]});return r;}
 componentDidMount(){window.addEventListener('statobr-transfer',this.transferListener);try{if(sessionStorage.getItem('statobr-show-update-receipt')){sessionStorage.removeItem('statobr-show-update-receipt');this.setState({open:true});}}catch{}this.refreshStatus().catch(()=>{});}
 componentWillUnmount(){window.removeEventListener('statobr-transfer',this.transferListener);if(this.timer!==undefined)window.clearTimeout(this.timer);}
 async check(){this.setState({busy:true,message:'Проверка GitHub…'});try{if(this.state.channelsEnabled){const r=await api('/api/updates/channels');const selected=r.channels.find((c:any)=>c.branch===this.state.branch)||r.channels[0];this.setState({channels:r.channels,selected:selected?.tag||'',message:'Доступны проверенные сборки.'});}else{const r=await api('/api/updates/check');this.setState({latest:r.latest,available:r.available,notes:r.notes,sizes:r.sizes||{},message:r.available?'Доступна новая версия.':'Установлена актуальная версия.'});}}catch(e){this.setState({message:String(e)});}finally{this.setState({busy:false});}}
 async install(){const s=this.state;const chosen=s.channels.find((c:any)=>c.tag===s.selected);if(!window.confirm((chosen?.preview?'Экспериментальная сборка использует отдельную папку исследований. ':'')+'Сохраните правки и закройте другие вкладки. Сервер перезапустится. Продолжить?'))return;
 const started=Date.now();this.setState({busy:true,receipt:null,message:'Запрос на установку отправлен…'});try{if(s.channelsEnabled)await api('/api/updates/switch','POST',{tag:s.selected});else await api('/api/updates/install','POST',{version:s.latest});}catch(e){this.setState({busy:false,message:String(e)});return;}
 const poll=async()=>{try{const r=await this.refreshStatus();if((r.tag||'v'+r.version)!==s.tag){try{sessionStorage.setItem('statobr-show-update-receipt','1');}catch{}window.location.reload();return;}if(Date.now()-started>5000&&r.status?.phase==='failed'&&(!r.status.updated_at||r.status.updated_at*1000>=started-1000)){this.setState({busy:false,message:r.status.message});return;}}catch{if(s.progressEnabled){try{const response=await fetch('http://127.0.0.1:8766/api/updates/progress?token='+encodeURIComponent(s.progressToken),{cache:'no-store'});const r=await response.json();if(response.ok&&r.bridge&&r.status?.started_at*1000>=started-1000)this.setState({receipt:r.status,message:'Сервер обновляется; журнал доступен.'});}catch{}}}if(Date.now()-started>45*60*1000){this.setState({busy:false,message:'Проверьте журнал запуска сервера.'});return;}this.timer=window.setTimeout(poll,1200);};this.timer=window.setTimeout(poll,1000);}
 async stop(){if(!window.confirm('Остановить локальный сервер? Сохраните изменения.'))return;try{await api('/api/updates/switch','POST',{action:'stop'});this.setState({busy:true,message:'Сервер остановлен. Закройте вкладку.'});}catch(e){this.setState({message:String(e)});}}
 render(){const s=this.state;const chosen=s.channels.find((c:any)=>c.tag===s.selected);const sizes=chosen?.sizes||s.sizes||{};const active=s.transfers.filter(v=>['running','processing'].includes(v.phase)).length;return <details className="panel update-panel transfer-center" open={s.open} onToggle={(e:any)=>{if(e.currentTarget.open!==s.open)this.setState({open:e.currentTarget.open});}}><summary><I n="download" size={20}/><span>{cloudBinding?'Центр загрузок':'Центр загрузок и обновлений'}{cloudBinding?null:<small className="transfer-test-marker">· Проверка 2.10.4</small>}</span><small>{s.current?'v'+s.current:'Локальный сервер'} · {s.branch}</small>{active||s.busy?<span className="transfer-active">{active+(s.busy?1:0)}</span>:null}</summary><div className="update-panel-body"><div className="transfer-tabs">{[['updates','Обновления'],['files','Загрузки и экспорт'],['history','История установок']].filter(([id])=>!cloudBinding||id==='files').map(([id,label])=><button key={id} className={'btn '+(s.tab===id?'primary':'secondary')} onClick={()=>this.setState({tab:id})}>{label}</button>)}</div><div className="transfer-mode"><span>Уровень подробности</span><button className={'btn '+(s.detailed?'secondary':'primary')} onClick={()=>{this.setState({detailed:false});try{uiLocalStorage.setItem('statobr-transfer-detail','compact');}catch{}}}>Кратко</button><button className={'btn '+(s.detailed?'primary':'secondary')} onClick={()=>{this.setState({detailed:true});try{uiLocalStorage.setItem('statobr-transfer-detail','detailed');}catch{}}}>Отладка</button></div>{s.tab==='updates'?<div style={{display:'contents'}}><div className="transfer-hero"><div><span className="eyebrow">УСТАНОВЛЕННАЯ СБОРКА</span><h2>{s.current||'—'}</h2><p>{s.branch} · {s.preview?'экспериментальная':'стабильная'}</p></div><div className="form-actions"><button className="btn secondary" disabled={s.busy} onClick={()=>this.check()}><I n="refresh" size={16}/> Проверить сборки</button>{s.channelsEnabled&&s.enabled?<button className="btn secondary" disabled={s.busy} onClick={()=>this.stop()}>Остановить сервер</button>:null}</div></div>{s.detailed?<div style={{display:'contents'}}><PathLine label="Корень установки" value={s.installation?.install_root}/><PathLine label="Активная сборка" value={s.installation?.active_path}/><PathLine label="Исследования" value={s.installation?.data_path}/><PathLine label="Журнал скрытого запуска" value={s.hidden?s.installation?.log_path:null}/></div>:null}{!s.progressEnabled?<p className="text-note">Для живого прогресса во время перезапуска нужен новый загрузчик из чистой установки. История старых установок может отсутствовать.</p>:null}<div className="form-actions">{s.channels.length?<select aria-label="Доступные сборки" value={s.selected} disabled={s.busy} onChange={(e:any)=>this.setState({selected:e.target.value})}>{s.channels.map((c:any)=><option key={c.tag} value={c.tag}>{c.preview?c.branch+' · '+c.tag.slice(-7):'Стабильная '+c.version}</option>)}</select>:null}{(s.channelsEnabled?chosen&&s.selected!==s.tag:s.available)?<button className="btn primary" disabled={s.busy||!s.enabled} onClick={()=>this.install()}><I n="download" size={16}/> Установить выбранную сборку</button>:null}</div>{sizes['Stat_obr_Research_Lab.zip']?<div className="transfer-counts"><div><b>{transferBytes(sizes['Stat_obr_Research_Lab.zip'])}</b><small>Полный архив</small></div>{sizes['Stat_obr_delta.zip']?<div><b>{transferBytes(sizes['Stat_obr_delta.zip'])}</b><small>Пакет изменений (если совместим)</small></div>:null}</div>:null}{s.message?<p role="status">{s.message}</p>:null}{(chosen?.notes||s.notes)?<details><summary>Что изменилось в выбранной сборке</summary><pre className="transfer-notes">{chosen?.notes||s.notes}</pre></details>:null}<UpdateReceipt item={s.receipt} detailed={s.detailed}/></div>:s.tab==='history'?<div style={{display:'contents'}}>{s.receipts.length?s.receipts.slice().reverse().map((v:any)=><UpdateReceipt key={v.id} item={v} detailed={s.detailed}/>):<p className="text-note">История установок пока пуста.</p>}</div>:<div style={{display:'contents'}}>{s.transfers.length?s.transfers.map(v=><div className="transfer-receipt" key={v.id}><div className="transfer-receipt-head"><div><strong>{v.name}</strong><small>{({export:'Экспорт',download:'Загрузка',preview:'Предпросмотр импорта',import:'Импорт'} as any)[v.kind]} · {new Date(v.at).toLocaleString('ru-RU')}</small></div>{chip(({running:'Передача',processing:'Обработка',success:'Готово','handed-off':'Передано браузеру',failed:'Ошибка',interrupted:'Прервано'} as any)[v.phase]||v.phase)}</div><TransferBar received={v.received} total={v.total} active={v.phase==='running'}/><small>{transferBytes(v.received)} / {transferBytes(v.total)}{transferPercent(v.received,v.total)}{v.rate?' · '+transferBytes(v.rate)+'/с':''}</small><p className="text-note">{v.detail||(v.phase==='handed-off'?'Конечное сохранение контролируется браузером.':v.phase==='interrupted'?'Страница была перезагружена; итог не подтверждён.':v.phase==='success'?'Операция завершена.':v.phase==='failed'?'Операция завершилась ошибкой.':'Передача файла…')}</p></div>):<p className="text-note">Здесь появятся импорт, экспорт и резервные копии.</p>}<button className="btn secondary" onClick={()=>{transferEntries=transferEntries.filter(v=>['running','processing'].includes(v.phase));try{uiLocalStorage.setItem('statobr-transfer-log-v1',JSON.stringify(transferEntries.map(v=>({...v,name:['preview','import'].includes(v.kind)?'Файл исследования':v.name,detail:undefined}))));}catch{}this.setState({transfers:transferEntries});}}>Очистить завершённые операции</button></div>}</div></details>;}
}
class App extends React.Component<{},State>{
 private tableRequestId:number=0;
 private projectRequestId:number=0;
 private datasetRequestId:number=0;
 private missingRequestId=0;
 constructor(props:{}){
 super(props);
 this.state={importFile:null,projects:[],datasets:[],projectId:'',datasetId:'',section:'overview',table:null,audit:null,versions:[],groups:[],reports:[],studies:[],actions:[],identity:null,visits:[],pairedRuns:[],repeatedRuns:[],
 loading:true,busy:false,notice:'',error:'',search:'',page:1,pageSize:30,createProjectOpen:false,newName:'',newDescription:'',uploadBusy:false,
 selectedCell:null,editValue:'',edits:[],editPreview:null, groupName:'',groupColumn:'',groupValue:'',groupJoin:'and',groupConditions:[],groupPreview:null,
 studyName:'',studyQuestion:'',studyHypothesis:'',studyDesign:'exploratory',studyGroupIds:[],studyReportIds:[],
 analysisColumns:[],analysisPaired:false,analysisAllowIdentifiers:false,analysisChart:'scatter',analysisPreview:null,analysisTitle:'Результат анализа',
 matchLeft:'',matchRight:'',matchLeftField:'',matchRightField:'',matchKind:'name',matchMode:'columns',matchCutoff:75,
 matchCandidates:[],matchSelected:[],matchPreview:null,
 identPatient:'',identVisit:'',identMeasurement:'',identAudit:null,
 longitudinalOutcome:'',longitudinalMethod:'friedman',visitsSelected:[],posthoc:false,visitPreview:null,doctor:null,mobileNavOpen:false,expertNavOpen:false,pathologyColumns:[],pathologyOutcomes:[],pathologyMinGroup:5,pathologyPreview:null,duplicateMode:'exact',duplicateColumns:[],duplicateName:'',duplicateCutoff:85,duplicates:[],selectedDuplicates:[],duplicateVersion:0,duplicateCount:0,duplicateTruncated:false,replacementColumn:'',replacementOld:'',replacementNew:'',replacementPreview:null,replacementSuggestions:[],replacementSuggestionsNew:[],imputeColumn:'',imputeMethod:'median',imputeValue:'',imputePreview:null,sidebarHidden:false,limitColumn:'',limitLow:'',limitHigh:'',limitPreview:null,missingMulti:false,missingSelected:null,missingMode:'any',missingIncludeBlank:true,missingPreview:null,missingAction:'fill'};
 }
 componentDidMount(){this.loadProjects();}
 async work(fn:()=>Promise<any>,message:string=''){
 this.setState({busy:true,error:'',notice:''});try{const output=await fn();this.setState({busy:false,notice:message});return output;}
 catch(e:any){this.setState({busy:false,error:e.message||String(e)});return null;}
 }
 async loadProjects(){try{const r=await api('/api/projects');this.setState({projects:r.projects,loading:false});let remembered:string|null=null;try{remembered=uiLocalStorage.getItem('statobr_project');}catch(_){}if(remembered&&r.projects.some((p:Project)=>p.id===remembered))await this.openProject(remembered);}catch(e:any){this.setState({loading:false,error:e.message});}}
 async openProject(pid:string){
 // A user may change projects while the old project's asynchronous requests
 // are still pending. Never install an old dataset list into the new project.
 const projectRequest=++this.projectRequestId;
 ++this.tableRequestId;
 ++this.datasetRequestId;
 this.setState({projectId:pid,section:'overview',mobileNavOpen:false,datasetId:'',table:null,audit:null,versions:[],datasets:[],edits:[],editPreview:null,error:'',matchCandidates:[],matchSelected:[]});try{uiLocalStorage.setItem('statobr_project',pid);}catch(_){}
 const out=await this.work(async()=>{const r=await api(u(pid,undefined,'/datasets'));
   if(projectRequest===this.projectRequestId&&this.state.projectId===pid)this.setState({datasets:r.datasets});return r;});
 if(projectRequest===this.projectRequestId&&this.state.projectId===pid&&out&&out.datasets.length)await this.openDataset(pid,out.datasets[0].id);
 }
 async openDataset(pid:string,did:string){
 if(this.state.projectId!==pid)return;
 ++this.tableRequestId;
 ++this.datasetRequestId;
 // Important: React batches setState in event handlers. Wait for the cleared
 // search/page state before requesting the new dataset. Otherwise the old
 // dataset's filter leaks into the new dataset (and it may appear empty).
 await new Promise<void>(resolve=>this.setState({datasetId:did,search:'',page:1,table:null,audit:null,editPreview:null,edits:[],analysisPreview:null,analysisColumns:[],groupPreview:null,groupColumn:'',groupConditions:[],pathologyColumns:[],pathologyOutcomes:[],pathologyPreview:null,longitudinalOutcome:'',visitsSelected:[],visitPreview:null,duplicateColumns:[],duplicates:[],selectedDuplicates:[],replacementPreview:null,replacementSuggestions:[],replacementSuggestionsNew:[],imputePreview:null,imputeColumn:'',limitPreview:null,missingMulti:false,missingAction:'fill',missingSelected:null,missingPreview:null},resolve));
 if(this.state.projectId===pid&&this.state.datasetId===did)await this.refreshDataset(pid,did);
 }
 async refreshDataset(pid=this.state.projectId,did=this.state.datasetId){
 if(!pid||!did)return;
 const encoded=u(pid,did);
 const selectedPid=pid,selectedDid=did;
 const loadRequest=++this.datasetRequestId;
 const tableRequest=this.tableRequestId;
 try{
 const [t,a,ver,g,st,r,ident,vis,pa,rep]=await Promise.all([
 api(encoded+`/table?page=${this.state.page}&size=${this.state.pageSize}&search=${encodeURIComponent(this.state.search)}`),api(encoded+'/audit'),api(encoded+'/versions'),api(encoded+'/groups'),api(encoded+'/studies'),api(encoded+'/reports'),api(encoded+'/identities'),api(encoded+'/visits'),api(encoded+'/paired'),api(encoded+'/repeated')]);
 const missingColumns=a.columns.filter((c:any)=>(c.effective_missing??c.missing)>0);
 const newData:Partial<State>={table:t,audit:a,versions:ver.versions,groups:g.groups,studies:st.studies,reports:r.reports,identity:ident.identity,visits:vis.visits,pairedRuns:pa.runs,repeatedRuns:rep.runs};
 if(!missingColumns.some((c:any)=>c.name===this.state.imputeColumn)){
   const only=missingColumns.length===1?missingColumns[0]:null;
   newData.imputeColumn=only?.name||'';
   newData.imputeMethod=only&&/int|float|double|decimal/i.test(only.dtype)?'median':'mode';
   newData.imputePreview=null;newData.missingPreview=null;
 }
 if(!this.state.analysisColumns.length){
   const warnings=new Set((a.columns||[]).filter((x:any)=>x.identifier_warning).map((x:any)=>x.name));
   const numerics=t.columns.filter((c:string)=>/^(int|float|Int|Float|double)/i.test(t.dtypes[c]||'')&&!warnings.has(c));
   newData.analysisColumns=(numerics.length?numerics:t.columns.filter((c:string)=>!warnings.has(c))).slice(0,2);
 }
 if(!this.state.groupColumn)newData.groupColumn=t.columns[0]||'';
 if(!this.state.longitudinalOutcome)newData.longitudinalOutcome=t.columns.find((c:string)=>t.dtypes[c].includes('float'))||t.columns[0]||'';
 if(ident.identity&&!ident.identity.stale){newData.identPatient=ident.identity.spec.patient[0]||'';newData.identVisit=ident.identity.spec.visit[0]||'';newData.identMeasurement=ident.identity.spec.measurement[0]||'';}
 if(loadRequest===this.datasetRequestId&&this.state.projectId===selectedPid&&this.state.datasetId===selectedDid){
   if(tableRequest!==this.tableRequestId)delete newData.table; // a newer page search owns the table
   this.setState(newData as any);
 }
 }catch(e:any){if(loadRequest===this.datasetRequestId&&this.state.projectId===selectedPid&&this.state.datasetId===selectedDid)this.setState({error:e.message});}
 }
 async refreshProjects(){const r=await api('/api/projects');this.setState({projects:r.projects});if(this.state.projectId){const ds=await api(u(this.state.projectId,undefined,'/datasets'));this.setState({datasets:ds.datasets});}}
 async createProject(){const {newName,newDescription}=this.state;const r=await this.work(()=>api('/api/projects','POST',{name:newName,description:newDescription}),'Проект создан');if(r){this.setState({createProjectOpen:false,newName:'',newDescription:''});await this.refreshProjects();await this.openProject(r.id);}}
 private pendingImportProject='';
 upload(file:File|null){if(file){this.pendingImportProject='';this.setState({importFile:file,error:''});}}
 demo(){const rows=['patient_id;визит;баланс;скорость'];
   for(let i=1;i<=6;i++){const id=String(i).padStart(3,'0');rows.push(id+';до;'+(10+i)+';'+(18+i),id+';после;'+(12+i+i%3)+';'+(20+i));}
   this.upload(new File([rows.join('\n')],'Пример стабилометрии.csv',{type:'text/csv'}));}
 async confirmImport(options:ImportOptions,name:string){
   const first=!this.state.projectId,file=this.state.importFile;
   if(!file)return;
   let pid=this.state.projectId||this.pendingImportProject;
   if(!pid){const project=await api('/api/projects','POST',{name,description:''});pid=project.id;this.pendingImportProject=pid;}
   const dataset=await sendImport(u(pid,undefined,'/datasets'),file,options);
   await this.refreshProjects();
   if(first)await this.openProject(pid);
   await this.openDataset(pid,dataset.id);
   this.setState({importFile:null,notice:'Таблица загружена',section:'data'});
 }
 async tablePage(page:number,search=this.state.search,size=this.state.pageSize){const requestId=++this.tableRequestId;this.setState({page,search,pageSize:size});const {projectId,datasetId}=this.state;if(!datasetId)return;try{const r=await api(u(projectId,datasetId)+`/table?page=${page}&size=${size}&search=${encodeURIComponent(search)}`);if(requestId===this.tableRequestId&&this.state.projectId===projectId&&this.state.datasetId===datasetId)this.setState({table:r});}catch(e:any){if(requestId===this.tableRequestId&&this.state.projectId===projectId&&this.state.datasetId===datasetId)this.setState({error:e.message});}}
 selectCell(r:any,col:string,meta:{id:string;position:number}){this.setState({selectedCell:{row_id:meta.id,position:meta.position,column:col,old:r[col]},editValue:r[col]===null?'':String(r[col]),editPreview:null});}
 queueEdit(){const sc=this.state.selectedCell;if(!sc)return;const edit:Edit={row_id:sc.row_id,column:sc.column,position:sc.position,value:this.state.editValue.trim()===''?null:this.state.editValue,old:sc.old};
 this.setState(s=>({edits:[...s.edits.filter(e=>e.row_id!==edit.row_id||e.column!==edit.column),edit],selectedCell:null,editPreview:null}));}
 async previewEdits(){const {projectId,datasetId,table,edits}=this.state;if(!table||!edits.length)return;
 const r=await this.work(()=>api(u(projectId,datasetId)+'/edits/preview','POST',{version:table.dataset.current_version,edits}));if(r)this.setState({editPreview:r});}
 async applyEdits(){const {projectId,datasetId,table,edits}=this.state;if(!table||!this.state.editPreview)return;
 const r=await this.work(()=>api(u(projectId,datasetId)+'/edits','POST',{version:table.dataset.current_version,edits,description:'Исправления в Research Lab'}),'Изменения сохранены как новая версия');if(r){this.setState({edits:[],editPreview:null,selectedCell:null});await this.refreshProjects();await this.refreshDataset();}}
 groupSpec(){
   const s=this.state,t=s.table!;
   const conditions:any[]=[{column:s.groupColumn||t.columns[0],operator:'eq',value:s.groupValue}];
   s.groupConditions.forEach(c=>conditions.push(c.operator==='between'?{column:c.column,operator:c.operator,lower:c.lower,upper:c.upper}:{column:c.column,operator:c.operator,value:c.value}));
   return {name:s.groupName||'Предпросмотр',source:'conditions',join:s.groupJoin,x:t.columns[0],y:t.columns[1]||t.columns[0],conditions};
 }
 async saveGroup(){const {projectId,datasetId,table}=this.state;if(!table)return;
 const r=await this.work(()=>api(u(projectId,datasetId)+'/groups','POST',{version:table.dataset.current_version,spec:this.groupSpec()}),'Группа сохранена');if(r){this.setState({groupName:'',groupPreview:null,groupConditions:[]});await this.refreshDataset();}}
 async previewGroup(){const {projectId,datasetId,table}=this.state;if(!table)return;
 const r=await this.work(()=>api(u(projectId,datasetId)+'/groups/preview','POST',{spec:this.groupSpec()}));if(r)this.setState({groupPreview:r});}
 async saveStudy(){const {projectId,datasetId,table,studyName,studyQuestion,studyHypothesis,studyDesign}=this.state;if(!table)return;
 const spec={name:studyName,question:studyQuestion,hypothesis:studyHypothesis,design:studyDesign,notes:'',group_ids:this.state.studyGroupIds,preset_ids:[],report_ids:this.state.studyReportIds,longitudinal_ids:[],repeated_ids:[]};
 const r=await this.work(()=>api(u(projectId,datasetId)+'/studies','POST',{version:table.dataset.current_version,spec}),'Исследовательская карточка сохранена');if(r){this.setState({studyName:'',studyQuestion:'',studyHypothesis:'',studyGroupIds:[],studyReportIds:[]});await this.refreshDataset();}}
 analysisPlan(){const cols=this.state.analysisColumns.filter(Boolean);return {columns:cols,roles:{},row_filter:{mode:'all'},paired:this.state.analysisPaired,chart:null,test_mode:'auto',alpha:0.05};}
 async previewAnalysis(){const {projectId,datasetId}=this.state;const r=await this.work(()=>api(u(projectId,datasetId)+'/analysis/preview','POST',{plan:this.analysisPlan(),confirm_identifier_analysis:this.state.analysisAllowIdentifiers}));if(r)this.setState({analysisPreview:r});}
 async saveAnalysis(){const {projectId,datasetId,table,analysisTitle}=this.state;if(!table)return;
 const r=await this.work(()=>api(u(projectId,datasetId)+'/analysis/save','POST',{plan:this.analysisPlan(),version:table.dataset.current_version,title:analysisTitle,confirm_identifier_analysis:this.state.analysisAllowIdentifiers}),'Анализ сохранён в проекте');if(r)await this.refreshDataset();}
 async findMatches(){const {projectId,matchLeft,matchRight,matchLeftField,matchRightField,matchKind,matchCutoff,datasets}=this.state;
 const ld=datasets.find(d=>d.id===matchLeft),rd=datasets.find(d=>d.id===matchRight);if(!ld||!rd)return;
 const b={left_id:ld.id,right_id:rd.id,left_version:ld.current_version,right_version:rd.current_version,fields:[{left:matchLeftField,right:matchRightField,kind:matchKind,strict:false,weight:1}],cutoff:matchCutoff,top_n:5};
 const r=await this.work(()=>api(u(projectId,undefined,'/matching/candidates'),'POST',b));if(r)this.setState({matchCandidates:r.candidates,matchSelected:[],matchPreview:null});}
 matchBody(){const {matchLeft,matchRight,matchLeftField,matchRightField,matchKind,matchCutoff,matchSelected,datasets,matchMode}=this.state;
 const ld=datasets.find(d=>d.id===matchLeft)!,rd=datasets.find(d=>d.id===matchRight)!;
 return {left_id:ld.id,right_id:rd.id,left_version:ld.current_version,right_version:rd.current_version,fields:[{left:matchLeftField,right:matchRightField,kind:matchKind,strict:false,weight:1}],cutoff:matchCutoff,top_n:5,mode:matchMode,pairs:matchSelected.map(s=>s.split(':').map(Number))};}
 async previewMatch(){const r=await this.work(()=>api(u(this.state.projectId,undefined,'/matching/preview'),'POST',this.matchBody()));if(r)this.setState({matchPreview:r});}
 async commitMatch(){const r=await this.work(()=>api(u(this.state.projectId,undefined,'/matching/commit'),'POST',this.matchBody()),'Создан отдельный объединённый набор данных');if(r){await this.refreshProjects();this.setState({matchSelected:[],matchCandidates:[],matchPreview:null,section:'data'});await this.openDataset(this.state.projectId,r.result_dataset.id);}}
 toggleMatch(row:any){const a=Number(row['Строка 1']),b=Number(row['Строка 2']),key=a+':'+b;
 this.setState(s=>{
 if(s.matchSelected.includes(key))return {matchSelected:s.matchSelected.filter(x=>x!==key),matchPreview:null};
 const sel=s.matchSelected.filter(v=>{const [i,j]=v.split(':').map(Number);return i!==a&&j!==b});return {matchSelected:[...sel,key],matchPreview:null};
 });}
 async saveIdentity(){const {projectId,datasetId,table,identPatient,identVisit,identMeasurement}=this.state;if(!table)return;
 const spec={patient:identPatient?[identPatient]:[],visit:identVisit?[identVisit]:[],measurement:identMeasurement?[identMeasurement]:[]};
 const r=await this.work(()=>api(u(projectId,datasetId)+'/identities','POST',{version:table.dataset.current_version,spec}),'Схема идентификаторов подтверждена');if(r)await this.refreshDataset();}
 async auditIdentity(){const {projectId,datasetId,identPatient,identVisit,identMeasurement}=this.state;const spec={patient:identPatient?[identPatient]:[],visit:identVisit?[identVisit]:[],measurement:identMeasurement?[identMeasurement]:[]};
 const r=await this.work(()=>api(u(projectId,datasetId)+'/identities/audit','POST',{spec}));if(r)this.setState({identAudit:r});}
 async previewVisit(){const {projectId,datasetId,visitsSelected,longitudinalOutcome,longitudinalMethod,posthoc,visits}=this.state;
 if(visitsSelected.length<2)return;
 const isRepeat=visitsSelected.length>2;
 const plan=isRepeat?{outcome:longitudinalOutcome,visits:visitsSelected.map(s=>JSON.parse(s)),method:'friedman',posthoc}:{outcome:longitudinalOutcome,baseline:JSON.parse(visitsSelected[0]),followup:JSON.parse(visitsSelected[1]),method:longitudinalMethod};
 const r=await this.work(()=>api(u(projectId,datasetId)+(isRepeat?'/repeated/preview':'/paired/preview'),'POST',{plan}));if(r)this.setState({visitPreview:r});}
 async saveVisit(){const {projectId,datasetId,table,visitsSelected,longitudinalOutcome,longitudinalMethod,posthoc}=this.state;if(!table||!this.state.visitPreview)return;
 const isRepeat=visitsSelected.length>2;
 const plan=isRepeat?{outcome:longitudinalOutcome,visits:visitsSelected.map(s=>JSON.parse(s)),method:'friedman',posthoc}:{outcome:longitudinalOutcome,baseline:JSON.parse(visitsSelected[0]),followup:JSON.parse(visitsSelected[1]),method:longitudinalMethod};
 const r=await this.work(()=>api(u(projectId,datasetId)+(isRepeat?'/repeated':'/paired'),'POST',{version:table.dataset.current_version,plan}),'Анализ визитов сохранён');if(r){this.setState({visitPreview:null});await this.refreshDataset();}}
 async previewPathology(){const s=this.state;
 const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/pathology/preview','POST',{
   pathologies:s.pathologyColumns,outcomes:s.pathologyOutcomes,min_group:s.pathologyMinGroup}));
 if(r)this.setState({pathologyPreview:r});}
 async savePathology(){const s=this.state;if(!s.table||!s.pathologyPreview)return;const version=s.table.dataset.current_version;
 const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/pathology/save','POST',{
   version,pathologies:s.pathologyColumns,
   outcomes:s.pathologyOutcomes,min_group:s.pathologyMinGroup,
   title:'Массовый анализ патологических признаков'}),'Результаты сохранены в проекте');
 if(r){await this.refreshDataset();this.setState({section:'reports',pathologyPreview:null});}}
 async searchDuplicates(){const s=this.state;if(!s.table)return;
 const body={mode:s.duplicateMode,columns:s.duplicateColumns.length?s.duplicateColumns:s.table.columns,
 name_column:s.duplicateName,cutoff:s.duplicateCutoff,exact_columns:[]};
 const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/duplicates/search','POST',body));
 if(r)this.setState({duplicates:r.candidates,duplicateCount:r.count,duplicateTruncated:r.truncated,duplicateVersion:r.source_version,selectedDuplicates:[]});}
 chooseDuplicate(item:any,choice:string){const a=String(item['Оставить строку']),b=String(item['Возможный дубликат']);
  this.setState((s:State)=>{const current=s.selectedDuplicates.filter(x=>x!==a+':'+b&&x!==b+':'+a);const pair=choice==='first'?b+':'+a:choice==='second'?a+':'+b:'';return {selectedDuplicates:pair?[...current,pair]:current};});}
 toggleDuplicate(item:any){const key=item['Оставить строку']+':'+item['Возможный дубликат'];
 this.setState(s=>({selectedDuplicates:s.selectedDuplicates.includes(key)?s.selectedDuplicates.filter(x=>x!==key):[...s.selectedDuplicates,key]}));}
 async removeDuplicates(){const s=this.state;if(!s.table||!s.selectedDuplicates.length)return;
 if(!window.confirm('Удалить '+new Set(s.selectedDuplicates.map((x:string)=>x.split(':')[1])).size+' выбранных записей из новой версии? Сначала проверьте совпадающие строки. Исходная версия сохранится.'))return;
 const body:any={version:s.duplicateVersion,mode:s.duplicateMode,columns:s.duplicateColumns.length?s.duplicateColumns:s.table.columns,
 name_column:s.duplicateName,cutoff:s.duplicateCutoff,exact_columns:[],pairs:s.selectedDuplicates.map(x=>x.split(':').map(Number))};
 if(s.duplicateMode!=='fuzzy')body['remove_positions']=Array.from(new Set<number>(s.selectedDuplicates.map(x=>Number(x.split(':')[1]))));
 const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/duplicates/remove','POST',body),'Подтверждённые дубликаты исключены в новой версии');
 if(r){this.setState({duplicates:[],selectedDuplicates:[]});await this.refreshProjects();await this.refreshDataset();}}
 async suggestReplacement(column:string,query:string='',target:'old'|'new'='old'){if(!column)return;
  const pid=this.state.projectId,did=this.state.datasetId;
  try{const r=await api(u(pid,did)+'/values?column='+encodeURIComponent(column)+'&q='+encodeURIComponent(query)+'&limit=60');
   if(pid===this.state.projectId&&did===this.state.datasetId&&column===this.state.replacementColumn&&query===(target==='old'?this.state.replacementOld:this.state.replacementNew))this.setState(target==='old'?{replacementSuggestions:r.values}:{replacementSuggestionsNew:r.values});}
  catch(_){this.setState(target==='old'?{replacementSuggestions:[]}:{replacementSuggestionsNew:[]});}}
 changeMissingOptions(options:Partial<State>){
   ++this.missingRequestId;
   this.setState({...options,imputePreview:null,missingPreview:null} as any);
 }
 imputeBody(){return {column:this.state.imputeColumn,method:this.state.imputeMethod,value:this.state.imputeValue};}
 async previewImputation(){const s=this.state;if(!s.imputeColumn)return;
  const request=++this.missingRequestId;
  const body=this.imputeBody(),version=s.table?.dataset.current_version,dataset=s.datasetId,project=s.projectId;
  const r=await this.work(()=>api(u(project,dataset)+'/imputation/preview','POST',body));
  if(r&&request===this.missingRequestId&&this.state.missingAction==='fill'&&this.state.projectId===project&&this.state.datasetId===dataset&&this.state.table?.dataset.current_version===version&&JSON.stringify(this.imputeBody())===JSON.stringify(body))this.setState({imputePreview:r});}
 async applyImputation(){const s=this.state,p=s.imputePreview;if(!p||!s.table)return;
  if(!window.confirm('Заполнить '+p.changed+' пропусков в столбце «'+p.column+'» и создать новую версию?'))return;
  const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/imputation/apply','POST',{...this.imputeBody(),version:p.version,token:p.token,confirm:true}),'Пропуски заполнены в новой версии; исходные записи остались в истории');
  if(r){this.setState({imputePreview:null,missingPreview:null});await this.refreshProjects();await this.refreshDataset();}}
 replaceBody(){return {version:this.state.table?.dataset.current_version,rules:[{column:this.state.replacementColumn,old:this.state.replacementOld,new:this.state.replacementNew.trim().toLowerCase()==='nan'?null:this.state.replacementNew}]};}
 async previewReplacement(){const s=this.state;const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/replacements/preview','POST',this.replaceBody()));if(r)this.setState({replacementPreview:r});}
 async applyReplacement(){const s=this.state;if(!s.replacementPreview)return;
 const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/replacements','POST',this.replaceBody()),'Замены сохранены как новая версия');
 if(r){this.setState({replacementPreview:null});await this.refreshProjects();await this.refreshDataset();}}
 limitBody(){return {version:this.state.table?.dataset.current_version,bounds:{[this.state.limitColumn]:{low:this.state.limitLow,high:this.state.limitHigh}}};}
 async previewLimit(){const s=this.state;const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/limits/preview','POST',this.limitBody()));if(r)this.setState({limitPreview:r});}
 async applyLimit(){const s=this.state;if(!s.limitPreview)return;
 const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/limits','POST',this.limitBody()),'Граничные значения помечены как пропущенные');
 if(r){this.setState({limitPreview:null});await this.refreshProjects();await this.refreshDataset();}}
 missingBody(){const s=this.state;return {columns:s.missingMulti?(s.missingSelected??s.table?.columns??[]):(s.imputeColumn?[s.imputeColumn]:[]),mode:s.missingMulti?s.missingMode:'any',include_blank:s.missingIncludeBlank};}
 async previewMissing(){const s=this.state,t=s.table;if(!t)return;
   const request=++this.missingRequestId;
   const body=this.missingBody(),version=t.dataset.current_version,dataset=s.datasetId,project=s.projectId;
   const r=await this.work(()=>api(u(project,dataset)+'/missing-rows/preview','POST',body));
   if(r&&request===this.missingRequestId&&this.state.missingAction==='delete'&&this.state.projectId===project&&this.state.datasetId===dataset&&this.state.table?.dataset.current_version===version&&JSON.stringify(this.missingBody())===JSON.stringify(body))this.setState({missingPreview:r});}
 async applyMissing(){const s=this.state,t=s.table,p=s.missingPreview;if(!t||!p)return;
   if(!window.confirm('Подтвердить исключение '+p.removed+' строк из новой версии? Исходный снимок сохранится.'))return;
   const body={...this.missingBody(),version:p.version,token:p.token,confirm:true};
   const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/missing-rows/apply','POST',body),'Строки исключены в новой версии. Исходная таблица доступна в истории.');
   if(r){this.setState({missingPreview:null,edits:[],editPreview:null});await this.refreshProjects();await this.refreshDataset();}}
 async runDoctor(){const r=await this.work(()=>api('/api/doctor'));if(r)this.setState({doctor:r});}
 navigate(section:Section){this.setState({section,error:'',notice:'',mobileNavOpen:false,expertNavOpen:this.state.expertNavOpen||navItems.slice(1).some(g=>g.items.some(i=>i.key===section))});if(section==='settings')this.runDoctor();}
 render(){const s=this.state,p=s.projects.find(p=>p.id===s.projectId),d=s.datasets.find(d=>d.id===s.datasetId);
 const sectionTitle=navItems.flatMap(g=>g.items).find(x=>x.key===s.section)?.label||'Обзор';
 return <div className={"shell "+(s.sidebarHidden?"sidebar-hidden":"")}>
 <aside className={"sidebar "+(s.mobileNavOpen?"mobile-open":"")} onKeyDown={(e:any)=>{if(e.key==='Escape'&&s.mobileNavOpen){this.setState({mobileNavOpen:false});document.querySelector<HTMLButtonElement>('.mobile-menu-button')?.focus();}}}><div className="brand" onClick={()=>this.navigate('overview')}><div className="brand-mark"><I n="studies" size={23}/></div><div><strong>Stat_obr</strong><small>RESEARCH LAB</small></div></div>
 <div className="project-switch"> <span className="muted-xxs">АКТИВНЫЙ ПРОЕКТ</span><select aria-label="Выбрать проект" value={s.projectId} onChange={(e:any)=>this.openProject(e.target.value)}><option value="">Все проекты</option>{s.projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></div>{s.projectId?<button className="mobile-menu-button" aria-label={s.mobileNavOpen?"Закрыть меню":"Открыть меню"} aria-expanded={s.mobileNavOpen} aria-controls="workspace-navigation" onClick={()=>this.setState({mobileNavOpen:!s.mobileNavOpen})}><I n={s.mobileNavOpen?"close":"overview"} size={18}/> Меню</button>:null}
 {s.projectId?<div className="sidebar-sections" id="workspace-navigation">{navItems.slice(0,1).map(g=><div className="nav-group" key={g.title}><p>{g.title}</p>{g.items.map(it=><button key={it.key} aria-current={s.section===it.key?'page':undefined} className={'nav-item '+(s.section===it.key?'selected':'')} onClick={()=>this.navigate(it.key)}><I n={it.icon} size={18}/><span>{it.label}</span>{s.section===it.key?<span className="nav-dot"/>:null}</button>)}</div>)}<button className="nav-expert-toggle" aria-expanded={s.expertNavOpen} onClick={()=>this.setState({expertNavOpen:!s.expertNavOpen})}><I n="settings" size={16}/>{s.expertNavOpen?'Скрыть дополнительные инструменты':'Показать дополнительные инструменты'}<I n="chevron" size={14}/></button>{s.expertNavOpen?navItems.slice(1).map(g=><div className="nav-group nav-extra" key={g.title}><p>{g.title}</p>{g.items.map(it=><button key={it.key} aria-current={s.section===it.key?'page':undefined} className={'nav-item '+(s.section===it.key?'selected':'')} onClick={()=>this.navigate(it.key)}><I n={it.icon} size={18}/><span>{it.label}</span>{s.section===it.key?<span className="nav-dot"/>:null}</button>)}</div>):null}</div>:<div className="onboard-side">Создайте первый проект, чтобы открыть исследовательскую среду.</div>}
 <div className="sidebar-foot"><span className="connection-dot"/> {cloudBinding?'Серверная среда':'Локальная среда'} <small>Research Lab</small></div></aside>
 <main className="main" onClick={()=>{if(s.mobileNavOpen)this.setState({mobileNavOpen:false});}}>
 <header className="topbar"><button className="btn subtle sidebar-toggle" aria-label={s.sidebarHidden?"Открыть боковую панель":"Скрыть боковую панель"} aria-expanded={!s.sidebarHidden} onClick={()=>this.setState({sidebarHidden:!s.sidebarHidden,mobileNavOpen:false})}><I n="overview" size={16}/>{s.sidebarHidden?"Показать меню":"Скрыть меню"}</button><div className="crumb"><span>Рабочая область</span><I n="chevron" size={14}/><span className="crumb-current">{p?p.name:'Проекты'}</span>{p?<span className="crumb-nest"><I n="chevron" size={14}/><span className="crumb-current">{sectionTitle}</span></span>:null}</div><div className="topactions"><span className="secure"><I n="shield" size={15}/> {cloudBinding?'Данные на сервере':'Данные локально'}</span><button className="icon-btn" title="Обновить" onClick={()=>s.projectId?this.refreshDataset():this.loadProjects()}><I n="refresh" size={17}/></button></div></header>
 <div className="workspace-content">
 {cloudBinding?<div className="note-strip" data-testid="cloud-storage-notice"><I n="alert"/> Данные будут отправлены на сервер, включая предпросмотр импорта. Закрытая альфа: используйте только синтетические данные.</div>:null}
 <UpdatePanel/>
 {s.error?<div className="toast error"><I n="alert"/><span>{s.error}</span><button aria-label="Закрыть сообщение" onClick={()=>this.setState({error:''})}><I n="close" size={15}/></button></div>:null}
 {s.notice?<div className="toast success"><I n="check"/><span>{s.notice}</span><button aria-label="Закрыть сообщение" onClick={()=>this.setState({notice:''})}><I n="close" size={15}/></button></div>:null}
 {s.loading?<div className="loading">Загружаем проекты…</div>:!s.projectId?this.renderProjects():<div>
 <div className="page-heading"><div><h1>{sectionTitle}</h1><p>{this.pageSubtitle()}</p></div><div className="heading-actions">{d?chip('Версия '+d.current_version,'teal'):null}{s.section==='data'?<label className="btn primary"><I n="upload" size={16}/> Загрузить таблицу<input type="file" accept=".csv,.xlsx,.xls,.json" hidden onChange={(e:any)=>{this.upload(e.target.files?.[0]||null);e.target.value='';}}/></label>:null}</div></div>
 <ScreenGuard key={s.projectId+'|'+s.section+'|'+s.datasetId} onBack={()=>this.navigate('overview')} renderContent={()=>!d&&s.section!=='overview'&&s.section!=='research-core'&&s.section!=='workflow'&&s.section!=='matching'&&s.section!=='settings'?this.noDataset():this.renderSection()}/>
 </div>}
 </div></main>
 {s.selectedCell?this.renderEditDrawer():null}
 {s.createProjectOpen?this.renderCreateDialog():null}
 {s.importFile?<ImportDialog file={s.importFile} first={!s.projectId} onClose={()=>this.setState({importFile:null})} onImport={(o:ImportOptions,n:string)=>this.confirmImport(o,n)}/>:null}
 </div>;
 }
 pageSubtitle(){const s=this.state;const subtitles:{[key:string]:string}={'descriptive':'Полная сводка по всем показателям или выбранному набору; исходные данные не изменяются.','quick':'Выберите таблицу и вопрос — остальное программа подготовит сама.','workflow':'Визуальные исполняемые цепочки обработки, статистики и воспроизводимых запусков.','dictionary':'Паспорта переменных, единицы измерения и безопасные формулы.','stat-design':'Роли переменных, проверка структуры и зафиксированные статистические планы.','research-core':'Протоколы, гипотезы, исследовательские материалы и проверяемые зависимости.',overview:'Единое пространство ваших данных, гипотез и результатов.',data:'Просматривайте записи, ищите значения и создавайте проверяемые версии.',quality:'Диагностика пропусков, дубликатов и типов переменных.',matching:'Объединяйте источники с явным подтверждением совпадений.',analysis:'Исследуйте закономерности и сохраняйте воспроизводимые расчёты.',pathology:'Массовое сравнение бинарных признаков и исследовательских показателей.',groups:'Формируйте выборки по сохраняемым условиям.',studies:'Каждая научная гипотеза — самостоятельный объект исследования.',visits:'Зависимые наблюдения одного пациента, несколько визитов.',reports:'Сохранённые статистические результаты и научные материалы.',history:'История происхождения и обработки наборов данных.',identity:'Проверенные ключи пациента, визита и измерения.',settings:'Диагностика целостности и защищённое резервное копирование.'};return subtitles[s.section]||'';}
 renderProjects(){const s=this.state;return <div><div className="page-heading"><div><h1>Ваши исследования</h1></div><button className="btn primary" onClick={()=>this.setState({createProjectOpen:true})}><I n="plus" size={17}/> Новый проект</button></div><section className="panel import-start"><div className="import-start-title"><span className="import-start-icon"><I n="upload" size={24}/></span><div><h2>Начать с таблицы</h2><p>CSV, Excel или JSON</p></div></div><div className="form-actions"><label className="btn primary">Открыть свою таблицу<input type="file" accept=".csv,.xlsx,.xls,.json" hidden onChange={(e:any)=>{this.upload(e.target.files?.[0]||null);e.target.value='';}}/></label><button className="btn secondary" onClick={()=>this.demo()}>Попробовать на примере</button></div></section>{s.projects.length?<div className="projects-grid">{s.projects.map(p=><button className="project-card" key={p.id} onClick={()=>this.openProject(p.id)}><div className="project-card-icon"><I n="studies" size={23}/></div><strong>{p.name}</strong>{p.description?<p>{p.description}</p>:null}<div className="project-card-foot"><span>Создан {p.created_at?.slice(0,10)}</span><I n="arrow" size={18}/></div></button>)}</div>:null}</div>}
 noDataset(){return <div className="empty-card"><div className="empty-icon"><I n="upload" size={30}/></div><h2>Пока нет таблиц</h2><p>Добавьте CSV, Excel или JSON, чтобы открыть этот инструмент.</p><label className="btn primary"><I n="upload" size={16}/> Загрузить таблицу<input type="file" hidden accept=".csv,.xlsx,.xls,.json" onChange={(e:any)=>{this.upload(e.target.files?.[0]||null);e.target.value='';}}/></label></div>}
 renderSection(){switch(this.state.section){case 'descriptive':return <DescriptiveStudioView key={this.state.projectId} projectId={this.state.projectId} datasets={this.state.datasets} defaultDatasetId={this.state.datasetId}/>;case 'quick':return <QuickAnalysisView defaultDatasetId={this.state.datasetId} onDescribe={async(did:string)=>{await this.openDataset(this.state.projectId,did);this.navigate('descriptive');}} projectId={this.state.projectId} datasets={this.state.datasets} onData={()=>this.navigate('data')} onAdvanced={()=>this.navigate('workflow')} onChooseDataset={(did:string)=>this.openDataset(this.state.projectId,did)} qualityTools={this.renderQuality(true)} audit={this.state.audit} versions={this.state.versions}/>;case 'workflow':return <WorkflowStudioView projectId={this.state.projectId} datasets={this.state.datasets} onPublished={async()=>{await this.refreshProjects();await this.refreshDataset();}}/>;case 'dictionary':return <DataIntelligenceView projectId={this.state.projectId} datasets={this.state.datasets} datasetId={this.state.datasetId} onCommitted={async()=>{await this.refreshProjects();await this.refreshDataset();}}/>;case 'stat-design':return <StatisticalDesignView projectId={this.state.projectId} datasets={this.state.datasets}/>;case 'research-core':return <ResearchCoreView projectId={this.state.projectId} datasets={this.state.datasets}/>;case 'overview':return this.renderOverview();case 'data':return this.renderData();case 'quality':return this.renderQuality();case 'matching':return this.renderMatching();case 'analysis':return this.renderAnalysis();case 'pathology':return this.renderPathology();case 'groups':return this.renderGroups();case 'studies':return this.renderStudies();case 'visits':return this.renderVisits();case 'reports':return this.renderReports();case 'history':return this.renderHistory();case 'identity':return this.renderIdentity();case 'settings':return this.renderSettings();}}
 renderOverview(){const s=this.state,rows=s.datasets;const latest=s.table;return <div>
 <div className="research-cta"><div><span className="eyebrow">RESEARCH LAB 2.6</span><h2>Начните с вопроса, не с формулы</h2><p>Выберите таблицу и задачу: описать показатели, сравнить группы или изучить связь. Экспертные инструменты доступны отдельно.</p></div><button className="btn primary" onClick={()=>this.navigate('quick')}>Начать простой анализ <I n="arrow" size={16}/></button></div>
 <div className="metrics"><div className="metric"><span>Наборов данных</span><strong>{rows.length}</strong><small>В текущем проекте</small></div><div className="metric"><span>Строк в активной таблице</span><strong>{latest?.total??'—'}</strong><small>{latest?.dataset.name||'Не выбрана'}</small></div><div className="metric"><span>Исследований</span><strong>{s.studies.length}</strong><small>Карточек гипотез</small></div><div className="metric"><span>Результатов анализа</span><strong>{s.reports.length+s.pairedRuns.length+s.repeatedRuns.length}</strong><small>Сохранённых расчётов</small></div></div>
 <div className="two-cols"><section className="panel"><header className="panel-head"><div><h3>Исследовательские данные</h3><p>Источники и текущие версии</p></div><button className="btn subtle" onClick={()=>this.navigate('data')}>Все данные <I n="arrow" size={15}/></button></header>
 {rows.length?rows.map(d=><button className={'dataset-line '+(d.id===s.datasetId?'active':'')} key={d.id} onClick={()=>this.openDataset(s.projectId,d.id).then(()=>this.navigate('data'))}><div className="file-badge"><I n="data" size={17}/></div><div><strong>{d.name}</strong><small>Последнее обновление · версия {d.current_version}</small></div>{chip('v'+d.current_version,'neutral')}<I n="chevron" size={16}/></button>):<div className="panel-empty">Данных пока нет. Откройте вкладку «Наборы данных», чтобы начать.</div>}
 </section><section className="panel"><header className="panel-head"><div><h3>Следующие действия</h3><p>Продолжите работу над исследованием</p></div></header>
 <div className="action-list"><button onClick={()=>this.navigate('data')}><div className="action-icon green"><I n="data"/></div><div><strong>Подготовить данные</strong><span>Просмотр, исправления, импорт</span></div><I n="chevron" size={16}/></button>
 <button onClick={()=>this.navigate('quick')}><div className="action-icon blue"><I n="analysis"/></div><div><strong>Провести статистический анализ</strong><span>Графики, тесты и статистика</span></div><I n="chevron" size={16}/></button>
 <button onClick={()=>this.navigate('studies')}><div className="action-icon amber"><I n="studies"/></div><div><strong>Сформулировать гипотезу</strong><span>Сохранить дизайн и исследовательский вопрос</span></div><I n="chevron" size={16}/></button></div></section></div>
 <div className="note-strip"><I n="shield"/><div><strong>Воспроизводимость по умолчанию</strong><span>Исходные файлы не меняются. Каждое подтверждённое редактирование создаёт новую версию с историей.</span></div></div></div>}
 datasetPicker(){const s=this.state;return <div className="dataset-toolbar"><div><strong>Активная таблица</strong><small>Выберите набор для просмотра и анализа</small></div><select aria-label="Активная таблица" value={s.datasetId} onChange={(e:any)=>this.openDataset(s.projectId,e.target.value)}>{s.datasets.map(d=><option key={d.id} value={d.id}>{d.name} · v{d.current_version}</option>)}</select></div>}
 renderData(){const s=this.state,t=s.table;if(!t)return this.noDataset();return <div>{this.datasetPicker()}<div className="metrics compact"><div className="metric"><span>Всего строк</span><strong>{t.total}</strong></div><div className="metric"><span>Столбцов</span><strong>{t.columns.length}</strong></div><div className="metric"><span>Найдено</span><strong>{t.filtered}</strong></div><div className="metric"><span>Ожидают применения</span><strong>{s.edits.length}</strong></div></div>
 <section className="panel dataset-panel"><div className="table-topbar"><div><h3>Таблица данных</h3><p>Для исправления нажмите на значение в ячейке.</p></div><div className="table-tools"><div className="searchbox"><I n="search" size={17}/><input aria-label="Поиск по таблице" placeholder="Поиск по значениям…" value={s.search} onChange={(e:any)=>this.tablePage(1,e.target.value)}/></div><select aria-label="Строк на странице" value={s.pageSize} onChange={(e:any)=>this.tablePage(1,s.search,Number(e.target.value))}>{[20,30,50,100].map(n=><option key={n}>{n}</option>)}</select><button className="btn subtle" onClick={()=>trackedDownload(u(s.projectId,s.datasetId,'/export.csv'),'dataset.csv')}><I n="download" size={16}/> CSV</button></div></div>
 <InteractiveGrid key={s.datasetId+'|'+t.dataset.current_version} table={t} project={s.projectId} search={s.search} identifierNames={(s.audit?.columns||[]).filter((c:any)=>c.identifier_warning).map((c:any)=>c.name)} edit={(r:any,c:string,m:any)=>this.selectCell(r,c,m)} describe={()=>this.navigate('descriptive')} refreshed={async()=>{await this.refreshProjects();await this.refreshDataset();}}/>
 <footer className="table-footer"><span>Показано {t.rows.length} из {t.filtered} записей · страница {t.page} из {t.pages}</span><div className="pager"><button disabled={t.page<=1} onClick={()=>this.tablePage(t.page-1)}>Назад</button><strong>{t.page} / {t.pages}</strong><button disabled={t.page>=t.pages} onClick={()=>this.tablePage(t.page+1)}>Вперёд</button></div></footer></section>
 {s.edits.length?card('Очередь исправлений',<div><div className="edit-rows">{s.edits.map((e,i)=><div className="edit-row" key={i}><div><strong>Строка {e.position+1} · {e.column}</strong><span>{exactCell(e.old)} → {exactCell(e.value)}</span></div><button className="icon-btn" onClick={()=>this.setState({edits:s.edits.filter((_,j)=>j!==i),editPreview:null})}><I n="close" size={16}/></button></div>)}</div><div className="form-actions"><button className="btn subtle" onClick={()=>this.setState({edits:[],editPreview:null})}>Очистить очередь</button><button className="btn secondary" onClick={()=>this.previewEdits()}>Проверить изменения</button>{s.editPreview?<button className="btn primary" onClick={()=>this.applyEdits()} disabled={s.busy}>Подтвердить и сохранить</button>:null}</div>{s.editPreview?<div className="note-strip"><I n="check"/> Подготовлено изменений: {s.editPreview.count}. После сохранения появится новая версия таблицы.</div>:null}</div>):null}</div>}
 renderMissingChoices(a:any){
   const s=this.state;
   const fill=s.missingAction==='fill';
   const multi=!fill&&s.missingMulti;
   const count=a.effective_missing??a.missing;
   if(!count)return <p className="note-strip"><I n="check"/>Пустых ячеек нет. Можно переходить к описанию показателей.</p>;
   const preview=fill?s.imputePreview:s.missingPreview;
   const updates=preview?(fill?preview.changed:preview.removed):0;
   const canPreview=multi?s.missingSelected?.length!==0:Boolean(s.imputeColumn);
   return card('Что сделать с пропусками?',<div className="missing-unified">
     {field('Показатель с пропусками',<select aria-label="Показатель с пропусками" disabled={multi} value={s.imputeColumn} onChange={(e:any)=>{
       const column=a.columns.find((c:any)=>c.name===e.target.value);
       this.changeMissingOptions({imputeColumn:column?.name||'',imputeMethod:column&&/int|float|double|decimal/i.test(column.dtype)?'median':'mode'});
     }}><option value="">Выберите показатель</option>{a.columns.filter((c:any)=>(c.effective_missing??c.missing)>0).map((c:any)=><option key={c.name} value={c.name}>{c.name} · пропусков {c.effective_missing??c.missing}</option>)}</select>)}
     <div className="missing-action-tabs" role="group" aria-label="Способ обработки пропусков">
       <button type="button" className={'missing-action-tab '+(fill?'active':'')} aria-pressed={fill} onClick={()=>this.changeMissingOptions({missingAction:'fill',missingMulti:false})}><I n="plus" size={18}/><span><strong>Заполнить пропуски</strong><small>Сохранить все строки</small></span></button>
       <button type="button" className={'missing-action-tab danger '+(!fill?'active':'')} aria-pressed={!fill} onClick={()=>this.changeMissingOptions({missingAction:'delete'})}><I n="close" size={18}/><span><strong>Удалить строки</strong><small>Исключить наблюдения целиком</small></span></button>
     </div>
     <div className="missing-action-body">
       {fill?<div className="imputation-fields">{field('Чем заполнить ячейки',<select aria-label="Метод заполнения пропусков" value={s.imputeMethod} onChange={(e:any)=>this.changeMissingOptions({imputeMethod:e.target.value})}><option value="median">Медианой</option><option value="mean">Средним арифметическим</option><option value="mode">Самым частым значением</option><option value="constant">Своим значением</option></select>)}
       {s.imputeMethod==='constant'?field('Значение',<input value={s.imputeValue} onChange={(e:any)=>this.changeMissingOptions({imputeValue:e.target.value})}/>):null}</div>:<div>
         <p>Из новой версии будут исключены целые строки с пропуском {multi?'по выбранному правилу.':s.imputeColumn?'в столбце «'+s.imputeColumn+'».':'в выбранном столбце.'}</p>
         <label className="missing-blank"><input type="checkbox" checked={multi} onChange={(e:any)=>this.changeMissingOptions({missingMulti:e.target.checked,missingSelected:s.imputeColumn?[s.imputeColumn]:null})}/>Проверить несколько столбцов</label>
         {multi?<div><div className="missing-controls">{field('Правило пропусков',<select aria-label="Правило пропусков" value={this.state.missingMode} onChange={(e:any)=>this.changeMissingOptions({missingMode:e.target.value})}><option value="any">Есть хотя бы один пропуск</option><option value="all">Пусты все выбранные поля</option></select>)}
     <label className="missing-blank"><input type="checkbox" checked={this.state.missingIncludeBlank} onChange={(e:any)=>this.changeMissingOptions({missingIncludeBlank:e.target.checked})}/> Считать пустой текст и пробелы пропусками</label></div>
     <div className="missing-columns-detail">
       <div className="row-between"><strong>Поля для проверки</strong><div><button className="link-btn" onClick={()=>this.changeMissingOptions({missingSelected:null})}>Все</button><span> · </span><button className="link-btn" onClick={()=>this.changeMissingOptions({missingSelected:[]})}>Очистить выбор</button></div></div>
       <div className="missing-checklist">{a.columns.map((c:any)=><label key={c.name}><input type="checkbox" checked={this.state.missingSelected===null||this.state.missingSelected.includes(c.name)} onChange={(e:any)=>{const checked=e.target.checked;const current=this.state.missingSelected===null?a.columns.map((x:any)=>x.name):this.state.missingSelected;this.changeMissingOptions({missingSelected:checked?[...current,c.name].filter((x:string,i:number,list:string[])=>list.indexOf(x)===i):current.filter((x:string)=>x!==c.name)});}}/><span>{c.name}</span><small>{c.effective_missing??c.missing} пропусков</small></label>)}</div>
     </div></div>:<label className="missing-blank"><input type="checkbox" checked={s.missingIncludeBlank} onChange={(e:any)=>this.changeMissingOptions({missingIncludeBlank:e.target.checked})}/>Считать пустой текст и пробелы пропусками</label>}
       </div>}
       <button className="btn secondary" disabled={s.busy||!canPreview||(fill&&s.imputeMethod==='constant'&&!s.imputeValue.trim())} onClick={()=>fill?this.previewImputation():this.previewMissing()}>Проверить результат</button>
       {fill?(this.state.imputePreview?<div className="preview-box" role="status"><strong>Ячеек к заполнению: {this.state.imputePreview.changed}. Значение: {fmt(this.state.imputePreview.value)} · останется строк: {a.rows}</strong><p className="stat-issue">{this.state.imputePreview.warning}</p><div className="mini-row-list">{this.state.imputePreview.sample.map((v:any)=><span key={v.row}>Строка {v.row}: — → {v.after}</span>)}</div></div>:null):(this.state.missingPreview?<div className="preview-box" role="status"><div className="metrics compact"><div className="metric"><span>Будет исключено</span><strong>{this.state.missingPreview.removed}</strong></div><div className="metric"><span>Останется строк</span><strong>{this.state.missingPreview.remaining}</strong></div></div>
       {this.state.missingPreview.remaining===0?<div className="note-strip"><I n="alert"/> Нельзя исключить все строки — действие заблокировано.</div>:null}
       <div className="missing-sample">{this.state.missingPreview.sample.slice(0,12).map((r:any)=><div key={r.position}><strong>Строка {r.row}</strong><span>Пустые поля: {r.missing_columns.join(', ')}</span><small>{Object.entries(r.values).slice(0,5).map(([k,v])=>k+': '+fmt(v)).join(' · ')}</small></div>)}</div>
       {this.state.missingPreview.sample_truncated?<p className="text-note">Показаны первые 12 записей. Проверка охватывает всю таблицу.</p>:null}
     </div>:null)}
       {preview&&updates>0?<div className="form-actions"><button className="btn primary" disabled={s.busy||(!fill&&preview.remaining===0)} onClick={()=>fill?this.applyImputation():this.applyMissing()}>{fill?'Заполнить ячейки ('+updates+')':'Исключить строки ('+updates+')'} · новая версия</button></div>:null}
     </div>
   </div>);
 }
 renderQuality(embedded:boolean=false){const a=this.state.audit;if(!a||!this.state.table||a.version!==this.state.table.dataset.current_version)return this.noDataset();return <div className={embedded?"quality-embedded":"quality-full"}>{!embedded?<div className="quality-overview">{this.datasetPicker()}<div className="metrics compact"><div className="metric"><span>Всего записей</span><strong>{a.rows}</strong></div><div className="metric"><span>Пропусков NaN/null</span><strong>{a.missing}</strong></div><div className="metric"><span>Полных дубликатов</span><strong>{a.duplicates}</strong></div><div className="metric"><span>Число показателей</span><strong>{a.columns.length}</strong></div></div>
 {card('Профиль переменных',<div className="data-scroll"><table className="data-table striped"><thead><tr>{['Поле','Тип','Заполнено','Пропусков','Уникальных','Полнота'].map(v=><th key={v}>{v}</th>)}</tr></thead><tbody>{a.columns.map((c:any)=><tr key={c.name}><td><strong>{c.name}</strong></td><td><code>{c.dtype}</code></td><td>{c.filled}</td><td>{c.missing?chip(String(c.missing),'warning'):chip('0','teal')}</td><td>{c.unique}</td><td><div className="progress"><span style={{width:`${a.rows?100*c.filled/a.rows:0}%`}}/></div>{a.rows?(100*c.filled/a.rows).toFixed(1):0}%</td></tr>)}</tbody></table></div>,'Автоматический аудит без изменения исходного набора данных')}
 <div className="data-scroll quality-type-table"><table className="data-table"><thead><tr><th>Переменная</th><th>Тип для анализа</th><th>Пропуски</th><th>Рекомендация</th></tr></thead><tbody>{(a.friendly_columns||[]).map((x:any)=><tr key={x.name}><td>{x.name}</td><td>{x.friendly_type}</td><td>{x.missing}</td><td>{x.warning||'Проверьте смысл переменной'}</td></tr>)}</tbody></table></div>
 <div className="note-strip"><I n="alert"/><div><strong>Проверка качества ≠ исправление</strong><span>Любые массовые операции сначала требуют предпросмотра и отдельно подтверждаются.</span></div></div></div>:null}
 {this.renderMissingChoices(a)}
 {qualityActions(embedded,<div className="quality-more-content"><div className="two-cols quality-cols"><section className="panel"><header className="panel-head"><div><h3>Поиск дубликатов</h3><p>Возможные совпадения не удаляются автоматически</p></div></header>
 {field('Режим',<select value={this.state.duplicateMode} onChange={(e:any)=>this.setState({duplicateMode:e.target.value,duplicates:[],selectedDuplicates:[]})}><option value="exact">Точное совпадение</option><option value="normalized">Нормализованное совпадение</option><option value="fuzzy">ФИО с опечатками</option></select>)}
 {this.state.duplicateMode==='fuzzy'?field('Столбец ФИО',<select value={this.state.duplicateName} onChange={(e:any)=>this.setState({duplicateName:e.target.value})}><option value="">Выберите</option>{this.state.table!.columns.map(c=><option key={c}>{c}</option>)}</select>):null}
 {this.state.duplicateMode!=='fuzzy'?<p className="text-note">По умолчанию сравниваются все столбцы. Совпадения в разных исследованиях требуют экспертного подтверждения.</p>:null}
 <button className="btn secondary" onClick={()=>this.searchDuplicates()}><I n="search" size={15}/> Найти кандидатов</button>
 {this.state.duplicates.length?<div><div className="note-strip">Найдено кандидатов: {this.state.duplicateCount}. {this.state.duplicateTruncated?'Показаны первые 300; для проверки остальных сузьте список условиями. ':''}Выбрано на удаление: {this.state.selectedDuplicates.length}. Сначала проверьте ВСЕ поля, затем решите, какую запись сохранить.</div><div className="dup-list full-duplicate-list">{this.state.duplicates.map((r:any,i:number)=>{const a=String(r['Оставить строку']),b=String(r['Возможный дубликат']);const keepA=a+':'+b,keepB=b+':'+a;const chosen=this.state.selectedDuplicates.includes(keepA)?'second':this.state.selectedDuplicates.includes(keepB)?'first':'none';return <div className="duplicate-pair" key={i}><strong>Возможное совпадение строк {a} и {b} · {fmt(r['Сходство, %'])}%</strong><div className="data-scroll"><table className="data-table"><thead><tr><th>Строка</th>{Object.keys(r.first_values||{}).map(c=><th key={c}>{c}</th>)}</tr></thead><tbody>{[{n:a,values:r.first_values},{n:b,values:r.second_values}].map(item=><tr key={item.n}><th>{item.n}</th>{Object.keys(r.first_values||{}).map(c=><td key={c}>{exactCell(item.values?.[c])}</td>)}</tr>)}</tbody></table></div><div className="dup-decision">{field('Что сделать с парой',<select aria-label={'Решение по паре '+a+' и '+b} value={chosen} onChange={(e:any)=>this.chooseDuplicate(r,e.target.value)}><option value="none">Пока не удалять</option><option value="second">Сохранить {a}, удалить {b}</option><option value="first">Сохранить {b}, удалить {a}</option></select>)}</div></div>})}</div><button className="btn primary" disabled={!this.state.selectedDuplicates.length||this.state.busy} onClick={()=>this.removeDuplicates()}>Исключить выбранные записи ({new Set(this.state.selectedDuplicates.map(x=>x.split(':')[1])).size})</button></div>:<div className="panel-empty">Кандидаты появятся после поиска</div>}</section>
 <section className="panel"><header className="panel-head"><div><h3>Массовая замена</h3><p>Замена значения во всём столбце с проверкой количества</p></div></header>
 {field('Столбец',<select value={this.state.replacementColumn} onChange={(e:any)=>{const column=e.target.value;this.setState({replacementColumn:column,replacementOld:'',replacementPreview:null,replacementSuggestions:[],replacementSuggestionsNew:[]},()=>{this.suggestReplacement(column,'','old');this.suggestReplacement(column,'','new');});}}><option value="">Выберите</option>{this.state.table!.columns.map(c=><option key={c}>{c}</option>)}</select>)}
 {field('Что заменить',<input list="replace-values-old" value={this.state.replacementOld} placeholder="Введите или выберите из списка" onChange={(e:any)=>{const v=e.target.value;this.setState({replacementOld:v,replacementPreview:null},()=>this.suggestReplacement(this.state.replacementColumn,v));}}/>)}
 {field('На что заменить',<input list="replace-values-new" value={this.state.replacementNew} placeholder="Новое значение, вариант из списка или NaN" onChange={(e:any)=>{const v=e.target.value;this.setState({replacementNew:v,replacementPreview:null},()=>this.suggestReplacement(this.state.replacementColumn,v,'new'));}}/>)}<datalist id="replace-values-old">{this.state.replacementSuggestions.map(x=><option key={x.value} value={x.value}>{x.count} записей</option>)}</datalist><datalist id="replace-values-new">{this.state.replacementSuggestionsNew.map(x=><option key={x.value} value={x.value}>{x.count} записей</option>)}</datalist><p className="text-note">Подсказки ищут значения во всём столбце по введённому тексту. Можно ввести новое значение вручную.</p>
 <div className="form-actions"><button className="btn secondary" disabled={!this.state.replacementColumn} onClick={()=>this.previewReplacement()}>Предпросмотр</button>{this.state.replacementPreview?<button className="btn primary" disabled={!this.state.replacementPreview.total} onClick={()=>this.applyReplacement()}>Применить</button>:null}</div>
 {this.state.replacementPreview?<div className="result-strip">Будет изменено ячеек: <strong>{this.state.replacementPreview.total}</strong></div>:null}</section></div>
 {card('Числовые лимиты',<div className="limit-row">{field('Числовой показатель',<select value={this.state.limitColumn} onChange={(e:any)=>this.setState({limitColumn:e.target.value,limitPreview:null})}><option value="">Выберите</option>{this.state.table!.columns.filter(c=>a.columns.find((x:any)=>x.name===c)?.dtype.match(/int|float/)).map(c=><option key={c}>{c}</option>)}</select>)}{field('Минимум',<input value={this.state.limitLow} placeholder="0" onChange={(e:any)=>this.setState({limitLow:e.target.value,limitPreview:null})}/>)}{field('Максимум',<input value={this.state.limitHigh} placeholder="100" onChange={(e:any)=>this.setState({limitHigh:e.target.value,limitPreview:null})}/>)}<button className="btn secondary" disabled={!this.state.limitColumn} onClick={()=>this.previewLimit()}>Проверить</button>{this.state.limitPreview?<button className="btn primary" disabled={!this.state.limitPreview.total} onClick={()=>this.applyLimit()}>Подтвердить</button>:null}{this.state.limitPreview?<span className="result-hint">Нарушений: {this.state.limitPreview.total}</span>:null}</div>,'Значения за пределами будут помечены как пропущенные — только после подтверждения')}
 </div>)}</div>}
 renderGroups(){const s=this.state,t=s.table;if(!t)return this.noDataset();return <div>{this.datasetPicker()}<div className="two-cols left-wide"><section className="panel"><header className="panel-head"><div><h3>Новая исследовательская группа</h3><p>Сохраните правило отбора, а не копию таблицы</p></div></header><div className="form-grid">
 {field('Название группы',<input value={s.groupName} placeholder="Например, обследуемые старше 60" onChange={(e:any)=>this.setState({groupName:e.target.value})}/>)}
 {field('Столбец условия',<select value={s.groupColumn} onChange={(e:any)=>this.setState({groupColumn:e.target.value})}>{t.columns.map(c=><option key={c}>{c}</option>)}</select>)}
 {field('Значение равно',<input value={s.groupValue} onChange={(e:any)=>this.setState({groupValue:e.target.value,groupPreview:null})} placeholder="Точное значение"/>,'Пропуски не включаются автоматически.')}
 {s.groupConditions.length?field('Объединять условия',<select value={s.groupJoin} onChange={(e:any)=>this.setState({groupJoin:e.target.value,groupPreview:null})}><option value="and">Все условия (И)</option><option value="or">Любое условие (ИЛИ)</option></select>):null}
 {s.groupConditions.map((c,i)=><div key={i} className="condition-row">
 {field('Доп. столбец',<select value={c.column} onChange={(e:any)=>{e.persist?.();this.setState(v=>({groupConditions:v.groupConditions.map((x,j)=>j===i?{...x,column:e.target.value}:x),groupPreview:null}));}}>{t.columns.map(col=><option key={col}>{col}</option>)}</select>)}
 {field('Оператор',<select value={c.operator} onChange={(e:any)=>{e.persist?.();this.setState(v=>({groupConditions:v.groupConditions.map((x,j)=>j===i?{...x,operator:e.target.value}:x),groupPreview:null}));}}><option value="eq">Равно</option><option value="ne">Не равно</option><option value="contains">Содержит</option><option value="between">Диапазон</option><option value="missing">Пусто</option><option value="filled">Заполнено</option></select>)}
 {c.operator==='between'?<div className="condition-limits"><input aria-label={'От '+(i+1)} placeholder="От" value={c.lower} onChange={(e:any)=>{e.persist?.();this.setState(v=>({groupConditions:v.groupConditions.map((x,j)=>j===i?{...x,lower:e.target.value}:x),groupPreview:null}));}}/><input aria-label={'До '+(i+1)} placeholder="До" value={c.upper} onChange={(e:any)=>{e.persist?.();this.setState(v=>({groupConditions:v.groupConditions.map((x,j)=>j===i?{...x,upper:e.target.value}:x),groupPreview:null}));}}/></div>:['missing','filled'].includes(c.operator)?null:field('Значение',<input value={c.value} onChange={(e:any)=>{e.persist?.();this.setState(v=>({groupConditions:v.groupConditions.map((x,j)=>j===i?{...x,value:e.target.value}:x),groupPreview:null}));}}/>)}
 <button className="icon-btn" aria-label={'Удалить условие '+(i+1)} onClick={()=>this.setState(v=>({groupConditions:v.groupConditions.filter((_,j)=>j!==i),groupPreview:null}))}><I n="close"/></button>
 </div>)}
 <button className="btn subtle" disabled={s.groupConditions.length>=8} onClick={()=>this.setState(v=>({groupConditions:[...v.groupConditions,{column:t.columns[0],operator:'eq',value:'',lower:'',upper:''}],groupPreview:null}))}><I n="plus" size={15}/> Добавить условие</button>
 </div><div className="form-actions"><button className="btn secondary" onClick={()=>this.previewGroup()}>Проверить состав</button><button className="btn primary" disabled={!s.groupName.trim()} onClick={()=>this.saveGroup()}>Сохранить группу</button></div>{s.groupPreview?<div className="result-strip"><I n="groups"/> Под правило подходят <strong>{s.groupPreview.count} из {s.groupPreview.total}</strong> наблюдений.</div>:null}</section>
 {card('Библиотека групп',s.groups.length?s.groups.map(g=><div className="library-row" key={g.id}><div><strong>{g.spec.name}</strong><small>Версия {g.source_version} · {g.spec.source==='conditions'?'По условиям':'Ручной выбор'}</small></div>{g.source_version!==t.dataset.current_version?chip('Проверить','warning'):chip('Актуальна','teal')}<button className="icon-btn" title="Удалить группу" onClick={async()=>{await this.work(()=>api(u(s.projectId,s.datasetId)+'/groups/'+g.id,'DELETE'));await this.refreshDataset();}}><I n="close" size={15}/></button></div>):<div className="panel-empty">Сохранённых групп пока нет</div>)}
 </div></div>}
 renderStudies(){const s=this.state,t=s.table;if(!t)return this.noDataset();return <div>{this.datasetPicker()}<div className="two-cols left-wide"><section className="panel"><header className="panel-head"><div><h3>Новая гипотеза</h3><p>Исследовательский вопрос и дизайн сохраняются отдельно от результатов</p></div></header><div className="form-grid">
 {field('Название',<input value={s.studyName} onChange={(e:any)=>this.setState({studyName:e.target.value})} placeholder="Влияние установки стоп"/>)}
 {field('Исследовательский вопрос',<textarea rows={3} value={s.studyQuestion} onChange={(e:any)=>this.setState({studyQuestion:e.target.value})} placeholder="Различаются ли показатели двух групп?"/>)}
 {field('Гипотеза',<textarea rows={3} value={s.studyHypothesis} onChange={(e:any)=>this.setState({studyHypothesis:e.target.value})} placeholder="Предполагается, что…"/>)}
 {field('Дизайн исследования',<select value={s.studyDesign} onChange={(e:any)=>this.setState({studyDesign:e.target.value})}><option value="exploratory">Разведочный анализ</option><option value="independent">Независимые наблюдения</option><option value="paired">Парные измерения</option><option value="repeated">Повторные измерения</option></select>)}
 <div className="link-picker"><strong>Связать с материалами текущей версии</strong><small>Сохранённая гипотеза будет знать, какие группы и расчёты использованы.</small>
 {s.groups.filter(g=>g.source_version===t.dataset.current_version).map(g=><label key={g.id}><input type="checkbox" checked={s.studyGroupIds.includes(g.id)} onChange={(e:any)=>{e.persist?.();this.setState(v=>({studyGroupIds:e.target.checked?[...v.studyGroupIds,g.id]:v.studyGroupIds.filter(x=>x!==g.id)}));}}/> Группа: {g.spec.name}</label>)}
 {s.reports.filter(r=>r.source_version===t.dataset.current_version).map(r=><label key={r.id}><input type="checkbox" checked={s.studyReportIds.includes(r.id)} onChange={(e:any)=>{e.persist?.();this.setState(v=>({studyReportIds:e.target.checked?[...v.studyReportIds,r.id]:v.studyReportIds.filter(x=>x!==r.id)}));}}/> Расчёт: {r.title}</label>)}
 {!s.groups.length&&!s.reports.length?<small>В этом наборе пока нет групп или расчётов.</small>:null}</div>
 </div><div className="form-actions"><button className="btn primary" disabled={!s.studyName.trim()||!s.studyQuestion.trim()} onClick={()=>this.saveStudy()}>Создать карточку</button></div></section>
 {card('Карточки исследований',s.studies.length?s.studies.map(st=><div className="study-card" key={st.id}><div className="row-between"><span className="eyebrow">РЕВИЗИЯ {st.revision}</span>{st.stale?chip('Требует проверки','warning'):chip('Актуально','teal')}</div><h4>{st.spec.name}</h4><p>{st.spec.question}</p><div className="study-meta">Дизайн: {st.spec.design} · Версия данных {st.source_version} · Групп: {st.spec.group_ids?.length||0} · Расчётов: {st.spec.report_ids?.length||0}</div></div>):<div className="panel-empty">Исследования ещё не созданы</div>)}
 </div></div>}
 renderAnalysis(){const s=this.state,t=s.table;if(!t)return this.noDataset();const p=s.analysisPreview;return <div>{this.datasetPicker()}<div className="analysis-grid"><section className="panel config-panel"><header className="panel-head"><div><h3>Настройка анализа</h3><p>Результат вычисляется Python-ядром</p></div></header>
 {field('Переменная X',<select value={s.analysisColumns[0]||''} onChange={(e:any)=>this.setState({analysisColumns:[e.target.value,s.analysisColumns[1]].filter(Boolean),analysisPreview:null})}><option value="">Выбрать</option>{t.columns.map(c=><option key={c} value={c}>{c}{s.audit?.columns?.find((x:any)=>x.name===c)?.identifier_warning?" · возможный ID":""}</option>)}</select>)}
 {field('Переменная Y',<select value={s.analysisColumns[1]||''} onChange={(e:any)=>this.setState({analysisColumns:[s.analysisColumns[0],e.target.value].filter(Boolean),analysisPreview:null})}><option value="">Не выбрана</option>{t.columns.filter(c=>c!==s.analysisColumns[0]).map(c=><option key={c} value={c}>{c}</option>)}</select>,'Для одномерного анализа оставьте поле пустым.')}
 <label className="toggle-line"><input type="checkbox" checked={s.analysisPaired} onChange={(e:any)=>this.setState({analysisPaired:e.target.checked,analysisPreview:null})}/> Парные наблюдения (только два числовых столбца)</label>
 <label className="toggle-line"><input type="checkbox" checked={s.analysisAllowIdentifiers} onChange={(e:any)=>this.setState({analysisAllowIdentifiers:e.target.checked,analysisPreview:null})}/> Разрешить анализ кодов/идентификаторов (для специальных исследований)</label>
 {field('Тип визуализации',<select value={s.analysisChart} onChange={(e:any)=>this.setState({analysisChart:e.target.value})}><option value="scatter">Диаграмма рассеяния</option><option value="hist">Гистограмма</option></select>)}
 <button className="btn primary full" disabled={s.busy||!s.analysisColumns.length} onClick={()=>this.previewAnalysis()}><I n="analysis" size={17}/> Выполнить анализ</button>
 {p?<div className="saved-form">{field('Название результата',<input value={s.analysisTitle} onChange={(e:any)=>this.setState({analysisTitle:e.target.value})}/>)}<button className="btn secondary full" onClick={()=>this.saveAnalysis()}><I n="plus" size={16}/> Сохранить расчёт</button></div>:null}</section>
 <div className="analysis-content"><section className="panel chart-panel"><header className="panel-head"><div><h3>Визуализация данных</h3><p>{p?`Полных наблюдений: ${p.n}`:'Выберите переменные и запустите расчёт'}</p></div>{p?chip('Рассчитано · v'+p.version,'teal'):null}</header>
 {p?<MiniChart rows={p.sample} cols={p.columns} kind={s.analysisChart}/>:<div className="chart-placeholder"><I n="analysis" size={40}/><strong>Здесь появится график</strong><span>Выполните анализ для визуализации и статистического результата</span></div>}</section>
 {p?card('Статистический результат',<div><div className="stats-cards"><div><small>Метод</small><strong>{p.result.name}</strong></div><div><small>p-значение</small><strong>{pFmt(p.result.p)}</strong></div><div><small>Размер эффекта</small><strong>{fmt(p.result.effect)}</strong></div></div>
 <div className="note-strip"><I n="studies"/><div><strong>Интерпретация метода</strong><span>{p.result.method_text||p.result.why?.join(' ')||'Дополнительная интерпретация не задана'}</span></div></div>{p.result.warnings?.length?<div className="warnings">{p.result.warnings.map((w:string,i:number)=><p key={i}><I n="alert" size={15}/>{w}</p>)}</div>:null}</div>):null}</div></div></div>}
 renderPathology(){const s=this.state,t=s.table,a=s.audit;if(!t||!a)return this.noDataset();
 const pathcols=a.columns.filter((c:any)=>!c.identifier_warning&&c.unique<=8&&c.unique>=2).map((c:any)=>c.name);
 const outcomes=a.columns.filter((c:any)=>/int|float/i.test(c.dtype)&&!c.identifier_warning).map((c:any)=>c.name);
 const p=s.pathologyPreview;
 return <div>{this.datasetPicker()}<div className="two-cols left-wide"><section className="panel"><header className="panel-head"><div><h3>Массовый анализ бинарных признаков</h3><p>Сравнение показателей у участников с признаком и без него</p></div></header>
 <div className="form-grid"><div className="link-picker"><strong>Признаки патологии</strong><small>Выберите столбцы с кодировкой 0/1 либо «да/нет».</small>
 {pathcols.map((c:string)=><label key={c}><input type="checkbox" checked={s.pathologyColumns.includes(c)} onChange={(e:any)=>{e.persist?.();this.setState(v=>({pathologyColumns:e.target.checked?[...v.pathologyColumns,c]:v.pathologyColumns.filter(x=>x!==c),pathologyPreview:null}));}}/>{c}</label>)}
 </div><div className="link-picker"><strong>Числовые показатели</strong><small>Используйте непрерывные результаты обследований, не ID участников.</small>
 {outcomes.map((c:string)=><label key={c}><input type="checkbox" checked={s.pathologyOutcomes.includes(c)} onChange={(e:any)=>{e.persist?.();this.setState(v=>({pathologyOutcomes:e.target.checked?[...v.pathologyOutcomes,c]:v.pathologyOutcomes.filter(x=>x!==c),pathologyPreview:null}));}}/>{c}</label>)}
 </div>{field('Минимум наблюдений в каждой группе',<input type="number" min="5" max="100" value={s.pathologyMinGroup} onChange={(e:any)=>this.setState({pathologyMinGroup:Number(e.target.value),pathologyPreview:null})}/>)}
 </div><div className="form-actions"><button className="btn primary" disabled={!s.pathologyColumns.length||!s.pathologyOutcomes.length||s.busy} onClick={()=>this.previewPathology()}>Выполнить массовое сравнение</button></div>
 <div className="note-strip"><I n="alert"/><span>Этот анализ показывает ассоциации, а не причины. Для повторных измерений используйте отдельные методы. Значимость корректируется по Бенджамини–Хохбергу.</span></div>
 </section><section className="panel"><header className="panel-head"><div><h3>Результаты и проверка кодировок</h3><p>{p?`${p.comparisons} проверок; версия ${p.version}`:'Выберите признаки и выполните анализ'}</p></div></header>
 {p?<div><div className="data-scroll"><table className="data-table"><thead><tr><th>Признак</th><th>Есть</th><th>Нет</th><th>Статус</th></tr></thead><tbody>{p.encoding.map((r:any,i:number)=><tr key={i}><td>{r['Признак']}</td><td>{r['Есть']}</td><td>{r['Нет']}</td><td>{r['Статус']}</td></tr>)}</tbody></table></div>
 <div className="data-scroll"><table className="data-table"><thead><tr>{['Патология','Показатель','n+','n−','Разница средних','p','p (BH)','Предупреждение'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{p.results.slice(0,250).map((r:any,i:number)=><tr key={i}>{['Патология','Показатель','n+','n−','Разница средних','p','p (BH)','Предупреждение'].map(x=><td key={x}>{fmt(r[x])}</td>)}</tr>)}</tbody></table></div>
 <div className="form-actions"><button className="btn primary" onClick={()=>this.savePathology()}>Сохранить в отчёты</button></div></div>:<div className="panel-empty">Здесь появятся описательная статистика и результаты тестов.</div>}
 </section></div></div>;}
 renderMatching(){const s=this.state;if(s.datasets.length<2)return <div className="empty-card"><div className="empty-icon"><I n="matching" size={29}/></div><h2>Для объединения нужны две таблицы</h2><p>Загрузите не менее двух источников в проект.</p><button className="btn primary" onClick={()=>this.navigate('data')}>Открыть данные</button></div>;
 const l=s.datasets.find(d=>d.id===s.matchLeft)||s.datasets[0],r=s.datasets.find(d=>d.id===s.matchRight&&d.id!==l.id)||s.datasets.find(d=>d.id!==l.id)!;
 const found=s.matchCandidates,chosen=s.matchSelected;
 return <div><div className="stepper"><span className="active">01 <strong>Источники</strong></span><span className={found.length?'active':''}>02 <strong>Кандидаты</strong></span><span className={chosen.length?'active':''}>03 <strong>Проверка</strong></span><span className={s.matchPreview?'active':''}>04 <strong>Сохранение</strong></span></div>
 {card('1. Выберите источники и правила сопоставления',<div><div className="form-grid two">
 {field('Таблица слева',<select value={l?.id} onChange={(e:any)=>this.setState({matchLeft:e.target.value,matchLeftField:'',matchCandidates:[],matchSelected:[],matchPreview:null})}>{s.datasets.map(d=><option key={d.id} value={d.id}>{d.name} · v{d.current_version}</option>)}</select>)}
 {field('Таблица справа',<select value={r?.id} onChange={(e:any)=>this.setState({matchRight:e.target.value,matchRightField:'',matchCandidates:[],matchSelected:[],matchPreview:null})}>{s.datasets.filter(d=>d.id!==l?.id).map(d=><option key={d.id} value={d.id}>{d.name} · v{d.current_version}</option>)}</select>)}
 {field('Столбец слева',<input placeholder="Например, ФИО" value={s.matchLeftField} onChange={(e:any)=>this.setState({matchLeftField:e.target.value})}/>)}
 {field('Столбец справа',<input placeholder="Например, Пациент" value={s.matchRightField} onChange={(e:any)=>this.setState({matchRightField:e.target.value})}/>)}
 {field('Правило сравнения',<select value={s.matchKind} onChange={(e:any)=>this.setState({matchKind:e.target.value})}><option value="name">ФИО (нечётко)</option><option value="text">Текст (нечётко)</option><option value="exact">Точное совпадение</option><option value="date">Дата</option></select>)}
 {field('Режим объединения',<select value={s.matchMode} onChange={(e:any)=>this.setState({matchMode:e.target.value})}><option value="columns">Добавить столбцы</option><option value="rows">Добавить строки</option><option value="full">Полное объединение</option></select>)}
 </div><div className="cutoff-row"><span>Минимальная похожесть: <strong>{s.matchCutoff}%</strong></span><input type="range" min="50" max="100" value={s.matchCutoff} onChange={(e:any)=>this.setState({matchCutoff:Number(e.target.value)})}/></div><div className="form-actions"><button className="btn primary" disabled={!s.matchLeftField||!s.matchRightField} onClick={()=>{this.setState({matchLeft:l.id,matchRight:r.id},()=>this.findMatches());}}>Найти возможные пары <I n="arrow" size={16}/></button></div></div>, 'Подтверждения остаются под контролем исследователя')}
 {found.length?card('2. Проверьте кандидатов',<div><div className="match-summary"><span>Найдено кандидатов: <strong>{found.length}</strong></span><span>Подтверждено: <strong>{chosen.length}</strong></span><span>Конфликты 1:1 предотвращаются при выборе</span></div><div className="data-scroll"><table className="data-table striped"><thead><tr><th>Выбрать</th>{Object.keys(found[0]).map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{found.slice(0,150).map((item,i)=>{const key=item['Строка 1']+':'+item['Строка 2'];return <tr key={i}><td><input type="checkbox" aria-label={'Подтвердить пару '+key} checked={chosen.includes(key)} onChange={()=>this.toggleMatch(item)}/></td>{Object.keys(found[0]).map(k=><td key={k}>{fmt(item[k])}</td>)}</tr>})}</tbody></table></div><div className="form-actions"><button className="btn secondary" disabled={!chosen.length} onClick={()=>this.previewMatch()}>Предпросмотр {chosen.length} пар</button></div></div>):null}
 {s.matchPreview?card('3. Подтвердите итог',<div><div className="metrics compact"><div className="metric"><span>Строк результата</span><strong>{s.matchPreview.rows}</strong></div><div className="metric"><span>Несопоставлено слева</span><strong>{s.matchPreview.left_unmatched}</strong></div><div className="metric"><span>Несопоставлено справа</span><strong>{s.matchPreview.right_unmatched}</strong></div><div className="metric"><span>Конфликтов значений</span><strong>{s.matchPreview.conflict_count}</strong></div></div><div className="note-strip"><I n="alert"/><div><strong>Изначальные значения сохраняются</strong><span>Объединение создаст новую таблицу. Источники не будут перезаписаны.</span></div></div><button className="btn primary" onClick={()=>this.commitMatch()}>Сохранить объединённую таблицу</button></div>):null}</div>}
 renderReports(){const s=this.state;if(!s.table)return this.noDataset();return <div>{this.datasetPicker()}{card('Библиотека результатов',s.reports.length?s.reports.map(r=><div className="report-card" key={r.id}><div className="report-icon"><I n="reports" size={18}/></div><div className="report-copy"><strong>{r.title}</strong><small>{r.text?.slice(0,230)}</small><div className="meta-row">Версия {r.source_version} · {r.created_at?.slice(0,16)} {r.stale?chip('Устарел','warning'):chip('Актуален','teal')}</div></div><a className="btn subtle" target="_blank" rel="noopener noreferrer" href={cloudDownloadUrl(u(s.projectId,s.datasetId,'/reports/'+r.id+'.html'))}>Открыть HTML <I n="arrow" size={14}/></a></div>):<div className="panel-empty">Пока нет сохранённых результатов. Создайте расчёт в разделе «Аналитика».</div>)}<div className="note-strip"><I n="shield"/><span>Отчёт всегда ссылается на конкретную версию данных. Устаревшие результаты не удаляются автоматически.</span></div></div>}
 renderHistory(){const s=this.state,t=s.table;if(!t)return this.noDataset();return <div>{this.datasetPicker()}{card('История версий',<div className="history-timeline">{s.versions.map(v=><div className="history-item" key={v.number}><div className="history-point"/><div><div className="row-between"><strong>Версия {v.number} · {v.operation}</strong>{v.number===t.dataset.current_version?chip('Текущая','teal'):null}</div><p>{v.created_at} · {v.rows} строк · {v.cols} столбцов</p>{v.number!==t.dataset.current_version?<button className="link-btn" onClick={async()=>{if(!window.confirm('Создать новую версию из исторического снимка v'+v.number+'?'))return;const r=await this.work(()=>api(u(s.projectId,s.datasetId)+'/restore','POST',{target_version:v.number,expected_version:t.dataset.current_version}),'Версия восстановлена как новый снимок');if(r){await this.refreshProjects();await this.refreshDataset();}}}>Восстановить как новую версию</button>:null}</div></div>)}</div>,'Исторические результаты остаются доступными')}
 </div>}
 renderIdentity(){const s=this.state,t=s.table;if(!t)return this.noDataset();return <div>{this.datasetPicker()}{card('Схема идентификаторов',<div><div className="form-grid two">
 {field('Ключ пациента',<select value={s.identPatient} onChange={(e:any)=>this.setState({identPatient:e.target.value,identAudit:null})}><option value="">Выберите поле</option>{t.columns.map(c=><option key={c}>{c}</option>)}</select>)}
 {field('Ключ визита',<select value={s.identVisit} onChange={(e:any)=>this.setState({identVisit:e.target.value,identAudit:null})}><option value="">Не задан</option>{t.columns.filter(c=>c!==s.identPatient).map(c=><option key={c}>{c}</option>)}</select>)}
 {field('Ключ измерения (необязательно)',<select value={s.identMeasurement} onChange={(e:any)=>this.setState({identMeasurement:e.target.value,identAudit:null})}><option value="">Не задан</option>{t.columns.filter(c=>c!==s.identPatient&&c!==s.identVisit).map(c=><option key={c}>{c}</option>)}</select>)}
 </div><div className="form-actions"><button className="btn secondary" onClick={()=>this.auditIdentity()}>Проверить идентификаторы</button><button className="btn primary" disabled={!s.identPatient} onClick={()=>this.saveIdentity()}>Сохранить схему ID</button></div>
 {s.identity?<div className="result-strip">{s.identity.stale?chip('Требует подтверждения','warning'):chip('Схема актуальна','teal')} Привязана к версии {s.identity.source_version}</div>:null}
 {s.identAudit?<pre className="json-panel">{JSON.stringify(s.identAudit,null,2)}</pre>:null}</div>,'ФИО нельзя считать доказательством идентичности. Выбирайте проверенный ключ')}
 </div>}
 renderVisits(){const s=this.state,t=s.table;if(!t)return this.noDataset();return <div>{this.datasetPicker()}{!s.identity||s.identity.stale?<div className="note-strip"><I n="alert"/><div><strong>Сначала настройте идентификаторы</strong><span>Для повторных измерений необходим подтверждённый ключ пациента и визита.</span></div><button className="btn subtle" onClick={()=>this.navigate('identity')}>Открыть ID</button></div>:<div className="two-cols left-wide">{card('План повторных измерений',<div>
 {field('Измеряемый показатель',<select value={s.longitudinalOutcome} onChange={(e:any)=>this.setState({longitudinalOutcome:e.target.value,visitPreview:null})}>{t.columns.map(c=><option key={c}>{c}</option>)}</select>)}
 {field('Выберите два или больше визита',<div className="visits-list">{s.visits.map(v=>{const vkey=JSON.stringify(v);return <label key={vkey}><input type="checkbox" checked={s.visitsSelected.includes(vkey)} onChange={(e:any)=>this.setState({visitsSelected:e.target.checked?[...s.visitsSelected,vkey]:s.visitsSelected.filter(x=>x!==vkey),visitPreview:null})}/><span>{v.join(' / ')}</span></label>})}</div>)}
 {s.visitsSelected.length===2?field('Метод сравнения',<select value={s.longitudinalMethod} onChange={(e:any)=>this.setState({longitudinalMethod:e.target.value,visitPreview:null})}><option value="paired_t">Парный t-критерий</option><option value="wilcoxon">Критерий Уилкоксона</option></select>):null}
 {s.visitsSelected.length>2?<label className="toggle-line"><input type="checkbox" checked={s.posthoc} onChange={(e:any)=>this.setState({posthoc:e.target.checked})}/> Попарные сравнения с поправкой Холма</label>:null}
 <div className="form-actions"><button className="btn secondary" disabled={s.visitsSelected.length<2} onClick={()=>this.previewVisit()}>Рассчитать</button>{s.visitPreview?<button className="btn primary" onClick={()=>this.saveVisit()}>Сохранить расчёт</button>:null}</div>
 </div>,'Два визита: парные критерии. Три и более: критерий Фридмана')}
 {card('Результат анализа',s.visitPreview?<pre className="json-panel">{JSON.stringify(s.visitPreview,null,2)}</pre>:<div className="panel-empty">Выберите визиты, чтобы рассчитать изменения показателя</div>)}
 </div>}
 {(s.pairedRuns.length||s.repeatedRuns.length)?card('Сохранённые расчёты',<div>{[...s.pairedRuns,...s.repeatedRuns].map(r=><div className="library-row" key={r.id}><div><strong>{r.plan?.outcome||'Повторные измерения'}</strong><small>{r.plan?.method||'Статистическая модель'} · версия {r.source_version}</small></div>{r.stale?chip('Требует проверки','warning'):chip('Актуально','teal')}</div>)}</div>):null}</div>}
 renderSettings(){const s=this.state;return <div><div className="two-cols left-wide">{card('Проверка рабочего пространства',<div><p className="text-note">Проверка контрольных сумм, ссылок на исторические данные и целостности SQLite. Диагностика не исправляет файлы автоматически.</p><button className="btn secondary" onClick={()=>this.runDoctor()}><I n="refresh" size={16}/> Запустить диагностику</button>{s.doctor?<pre className="json-panel">{JSON.stringify(s.doctor,null,2)}</pre>:null}</div>)}
 {card('Резервная копия',<div><p className="text-note">Сохранит исследования, историю, результаты и служебные ключи в архив. Копия может содержать персональные сведения — храните её защищённо.</p><button onClick={()=>trackedDownload('/api/backup.zip','statobr_workspace_backup.zip')} className="btn primary"><I n="download" size={16}/> Скачать резервную копию</button><div className="note-strip"><I n="shield"/><span>{cloudBinding?'Закрытая серверная альфа. Используйте только синтетические данные и храните резервные копии отдельно.':'Сервер работает только на 127.0.0.1. Не публикуйте его в интернете без отдельной системы безопасности.'}</span></div></div>)}
 </div></div>}
 renderEditDrawer(){const s=this.state,sc=s.selectedCell!;return <div className="modal-backdrop" onClick={()=>this.setState({selectedCell:null})}><div className="edit-drawer" role="dialog" aria-modal="true" aria-label="Изменить значение" onClick={(e:any)=>e.stopPropagation()}><div className="drawer-head"><div><div className="eyebrow">РЕДАКТИРОВАНИЕ ДАННЫХ</div><h2>Изменить значение</h2></div><button className="icon-btn" aria-label="Закрыть редактор" onClick={()=>this.setState({selectedCell:null})}><I n="close" size={20}/></button></div><div className="drawer-body"><div className="info-pair"><span>Строка</span><strong>{sc.position+1}</strong></div><div className="info-pair"><span>Столбец</span><strong>{sc.column}</strong></div><div className="info-pair"><span>Исходное значение</span><strong>{exactCell(sc.old)}</strong></div>{field('Новое значение',<input autoFocus value={s.editValue} onChange={(e:any)=>this.setState({editValue:e.target.value})}/>,'Пустая строка будет сохранена как пропуск.')}
 <div className="note-strip"><I n="shield"/><span>Добавление в очередь пока не изменяет данные. После проверки правка создаст новую версию.</span></div></div><div className="drawer-actions"><button className="btn subtle" onClick={()=>this.setState({selectedCell:null})}>Отмена</button><button className="btn primary" onClick={()=>this.queueEdit()}>Добавить в очередь</button></div></div></div>}
 renderCreateDialog(){const s=this.state;return <div className="modal-backdrop" onClick={()=>this.setState({createProjectOpen:false})}><div className="modal" role="dialog" aria-modal="true" aria-label="Новый проект" onClick={(e:any)=>e.stopPropagation()}><div className="drawer-head"><div><div className="eyebrow">НОВЫЙ ПРОЕКТ</div><h2>Начните исследование</h2></div><button className="icon-btn" aria-label="Закрыть создание проекта" onClick={()=>this.setState({createProjectOpen:false})}><I n="close" size={20}/></button></div><div className="form-grid">{field('Название проекта',<input autoFocus value={s.newName} onChange={(e:any)=>this.setState({newName:e.target.value})} placeholder="Например, Исследование постурального баланса"/>)}{field('Описание (необязательно)',<textarea rows={3} value={s.newDescription} onChange={(e:any)=>this.setState({newDescription:e.target.value})} placeholder="Цель и краткое описание исследования"/>)}</div><div className="form-actions"><button className="btn subtle" onClick={()=>this.setState({createProjectOpen:false})}>Отмена</button><button className="btn primary" disabled={!s.newName.trim()||s.busy} onClick={()=>this.createProject()}>Создать проект</button></div></div></div>}
}
ReactDOM.render(<RootGuard><App/></RootGuard>,document.getElementById('root'));
