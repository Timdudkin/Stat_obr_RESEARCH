interface GridProps {
 key?:string;
 table:DatasetTable; project:string; search:string; identifierNames:string[];
 edit:(row:any,col:string,meta:{id:string;position:number})=>void;
 describe:()=>void; refreshed:()=>Promise<void>;
}
const gridTitles:{[key:string]:string}={summary:'Сводка',paired:'Сравнение измерений',correlation:'Связь показателей',groups:'Сравнение по группам'};
function gridNumber(key:string,v:any){
 if(key==='p')return pFmt(v);
 if(typeof v==='number'&&v!==0&&Math.abs(v)<0.001)return v.toExponential(2).replace('.',',');
 return fmt(v);
}
class InteractiveGrid extends React.Component<GridProps,any>{
 private token=0;
 private detailToken=0;
 constructor(props:GridProps){super(props);this.state={cols:[],categories:[],all:false,mode:'',confirmed:false,result:null,error:'',busy:false,detail:null,showChart:false,full:false,target:'',savePreview:null,saving:false};}
 componentWillUnmount(){++this.token;++this.detailToken;}
 componentDidUpdate(old:GridProps){
   if(old.search!==this.props.search)this.reset({});
 }
 reset(change:any,then?:()=>void){++this.token;++this.detailToken;this.setState({result:null,detail:null,delta:false,mode:'',confirmed:false,busy:false,error:'',savePreview:null,showChart:false,...change},then);}
 isNumber(c:string){return /^(int|uint|float|double|decimal)/i.test(this.props.table.dtypes[c])&&!this.state.categories.includes(c)&&!this.props.identifierNames.includes(c);}
 toggle(c:string){const cols:string[]=this.state.cols;
   if(cols.length===2&&!cols.includes(c)){this.setState({error:'Уже выбраны два столбца. Снимите одну отметку.'});return;}
   const next=cols.includes(c)?cols.filter(x=>x!==c):[...cols,c];
   this.reset({cols:next},()=>{if(next.length===1)this.run('summary');});
 }
 route(){return u(this.props.project,this.props.table.dataset.id,'/table-analysis');}
 async run(mode:string){
   const s=this.state, id=++this.token;++this.detailToken;
   const spec={mode,columns:[...s.cols],numeric:s.cols.filter((c:string)=>this.isNumber(c)),confirmed:s.confirmed,
      version:this.props.table.dataset.current_version,search:s.all?'':this.props.search};
   this.setState({busy:true,mode,result:null,detail:null,error:'',savePreview:null,showChart:false});
   try{const result=await api(this.route(),'POST',spec);if(id===this.token)this.setState({busy:false,result,spec,target:mode==='paired'?'Δ '+s.cols[1]+' − '+s.cols[0]:''});}
   catch(e:any){if(id===this.token)this.setState({busy:false,error:e.message});}
 }
 async rows(subset:string,page=1,level=''){
   const id=++this.detailToken, spec=this.state.spec;
   try{const detail=await api(this.route(),'POST',{...spec,detail:true,subset,page,level});
     if(id===this.detailToken)this.setState({detail:{...detail,subset,page,level},error:''});}
   catch(e:any){if(id===this.detailToken)this.setState({error:e.message});}
 }
 async saveDelta(apply:boolean){
   const {spec,target,savePreview}=this.state,id=this.token;const base=u(this.props.project,this.props.table.dataset.id,'/derived');
   const formula='col('+JSON.stringify(spec.columns[1])+') - col('+JSON.stringify(spec.columns[0])+')';
   this.setState({saving:true,error:''});
   try{if(apply){await api(base+'/apply','POST',{version:spec.version,target,formula,token:savePreview.token,confirm:true});await this.props.refreshed();}
     else {const p=await api(base+'/preview','POST',{target,formula});if(id===this.token)this.setState({savePreview:p});}
   }catch(e:any){if(id===this.token)this.setState({error:e.message});}
   finally{if(id===this.token)this.setState({saving:false});}
 }
 download(){const r=this.state.result,lines=[gridTitles[r.mode],r.dataset+' · версия '+r.version,r.columns.join(' → '),
   r.search?'Поиск: '+r.search:'Вся таблица','Всего строк: '+r.total,'В выборке: '+r.scope,'Использовано: '+r.used,'Исключено: '+r.excluded];
   if(r.mode==='paired')lines.push('Разность: '+r.columns[1]+' − '+r.columns[0]);
   Object.keys(r.exclusion_reasons).forEach(reason=>lines.push(reason+' · строк: '+r.exclusion_reasons[reason]));
   Object.keys(r.metrics).forEach(k=>lines.push(k+': '+gridNumber(k,r.metrics[k])));
   r.groups.forEach((g:any)=>lines.push(g.label+' · n = '+g.n+(g.mean!=null?' · среднее '+fmt(g.mean):' · '+fmt(g.percent)+'%')));
   lines.push(...r.notes);const url=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\n')],{type:'text/plain;charset=utf-8'}));
   const a=document.createElement('a');a.href=url;a.download='Stat_obr_'+r.mode+'_v'+r.version+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
 }
 chart(r:any){
   if(r.bars.length){const max=Math.max(...r.bars.map((b:any)=>b.n),1);return <div>{r.bars.map((b:any,i:number)=><div className="ig-bar" key={i}>{b.label}<meter min={0} max={max} value={b.n}/>{b.n}</div>)}</div>;}
   if(!r.points.length)return null;
   const xs=r.points.map((p:number[])=>p[0]),ys=r.points.map((p:number[])=>p[1]);
   const x=Math.min(...xs),y=Math.min(...ys),dx=Math.max(...xs)-x||1,dy=Math.max(...ys)-y||1;
   return <figure><svg viewBox="0 0 300 170" role="img" aria-label="Диаграмма рассеяния"><path d="M10 5 V160 H295" fill="none" stroke="currentColor"/>{r.points.map((p:number[],i:number)=><circle key={i} cx={12+280*(p[0]-x)/dx} cy={157-150*(p[1]-y)/dy} r={3} fill="#14796f"><title>{p.join(' · ')}</title></circle>)}</svg><figcaption>X — {r.columns[0]}, Y — {r.columns[1]}. Точек: {r.points.length} из {r.used}.</figcaption></figure>;
 }
 render(){const {table:t,search}=this.props,s=this.state,r=s.result,d=s.detail,cols:string[]=s.cols,nums=cols.filter(c=>this.isNumber(c));
   const category=cols.find(c=>!this.isNumber(c));
   const latest=t.search===search, show=!!cols.length, locked=s.saving;
   const run=(m:string)=>this.run(m);
   return <div className={show?'ig-layout':'ig-empty'}>
    <div className="ig-grid"><div className="ig-tools"><span>{cols.length?'Выбрано: '+cols.join(' · '):'Отметьте один или два столбца для анализа'}</span>
    {!show?<button className="btn subtle" onClick={this.props.describe}>Описать всю таблицу</button>:<button disabled={locked} onClick={()=>this.reset({cols:[]})}>Снять выбор</button>}</div>
    <div className="data-scroll"><table className="data-table"><thead><tr><th className="position">№</th>{t.columns.map(c=><th key={c} className={cols.includes(c)?'ig-selected':''}><label><input type="checkbox" aria-label={'Выбрать столбец '+c} checked={cols.includes(c)} disabled={locked} onChange={()=>this.toggle(c)}/> {c}</label><small>{t.dtypes[c]}</small></th>)}{r?.mode==='paired'&&s.delta?<th>Δ {cols[1]} − {cols[0]}</th>:null}</tr></thead>
    <tbody>{t.rows.map((row,i)=>{const meta=t.row_meta[i],excluded=cols.some(c=>row[c]==null||String(row[c]).trim()==='');
     return <tr key={meta.id} className={r&&latest?(excluded?'ig-excluded':d?.subset==='category'&&category&&String(row[category])===d.level?'ig-match':'ig-used'):''}><td className="position">{meta.position+1}</td>{t.columns.map(c=><td key={c}><button className={'cell-btn '+(row[c]==null?'missing':'')} title="Редактировать значение" onClick={()=>this.props.edit(row,c,meta)}>{exactCell(row[c])}</button></td>)}{r?.mode==='paired'&&s.delta?<td>{excluded?'—':fmt(Number(row[cols[1]])-Number(row[cols[0]]))}</td>:null}</tr>;})}{!t.rows.length?<tr><td colSpan={t.columns.length+1}>Совпадений нет</td></tr>:null}</tbody></table></div></div>
    {show?<aside className="ig-panel"><h3>Анализ столбцов</h3><fieldset disabled={locked}><label>Выборка <select aria-label="Выборка анализа" value={s.all?'all':'filter'} onChange={(e:any)=>this.reset({all:e.target.value==='all'},()=>{if(cols.length===1)run('summary');})}><option value="filter">{search?'После поиска: '+(latest?t.filtered:'…'):'Все строки: '+t.total}</option>{search||s.all?<option value="all">Вся таблица: {t.total}</option>:null}</select></label>
    {cols.filter(c=>/^(int|uint|float|double)/i.test(t.dtypes[c])&&!this.props.identifierNames.includes(c)).map(c=><label key={c}><input type="checkbox" checked={s.categories.includes(c)} onChange={(e:any)=>this.reset({categories:e.target.checked?[...s.categories,c]:s.categories.filter((v:string)=>v!==c)},()=>{if(cols.length===1)run('summary');})}/> «{c}» — коды категорий</label>)}
    {cols.length===1?<button onClick={()=>run('summary')}>Рассчитать сводку</button>:nums.length===2?<div><button onClick={()=>this.reset({mode:'paired',delta:false})}>Сравнить измерения</button><button onClick={()=>run('correlation')}>Проверить связь</button>
    {s.mode==='paired'?<div><p>Изменение: {cols[1]} − {cols[0]}</p><button onClick={()=>this.reset({cols:[cols[1],cols[0]],mode:'paired',delta:false})}>Поменять порядок</button><label><input type="checkbox" checked={s.confirmed} onChange={(e:any)=>this.reset({mode:'paired',confirmed:e.target.checked})}/> В каждой строке оба измерения относятся к одному участнику</label><button className="btn primary" disabled={!s.confirmed||s.busy} onClick={()=>run('paired')}>Рассчитать изменение</button></div>:null}</div>:nums.length===1?<button onClick={()=>run('groups')}>Сравнить по группам</button>:<p>Выберите одну категорию для просмотра частот.</p>}
    {s.busy?<p role="status">Идёт расчёт…</p>:null}{s.error?<p role="alert">{s.error}</p>:null}
    {r?<section data-testid="grid-result"><h3>{gridTitles[r.mode]}</h3><p>{r.dataset} · версия {r.version}<br/>{r.search?'После поиска «'+r.search+'»':'Вся таблица'} · {r.scope} из {r.total} строк</p>
    <button onClick={()=>this.rows('used')}>Использовано: {r.used}</button><button onClick={()=>this.rows('excluded')}>Исключено: {r.excluded}</button>
    <div className="ig-display" role="group" aria-label="Подробность результата">{[false,true].map(full=><button aria-pressed={s.full===full} key={String(full)} onClick={()=>this.setState({full})}>{full?'Полностью':'Кратко'}</button>)}</div>
    {Object.keys(r.metrics).filter(k=>s.full||!['Минимум','Максимум','Медиана изменения','95% ДИ от','95% ДИ до'].includes(k)).map(k=><div className="ig-metric" key={k}><span>{k}</span><strong>{gridNumber(k,r.metrics[k])}</strong></div>)}
    {r.groups.length?<div className="ig-levels">{r.groups.map((g:any,i:number)=><button disabled={g.aggregate} key={i} onClick={()=>this.rows('category',1,g.label)}>{g.label} · n = {g.n}{g.mean!=null?' · среднее '+fmt(g.mean):' · '+fmt(g.percent)+'%'}</button>)}</div>:null}
    {r.points.length||r.bars.length?<button onClick={()=>this.setState({showChart:!s.showChart})}>{s.showChart?'Скрыть график':'Построить график'}</button>:null}{s.showChart?this.chart(r):null}
    {r.mode==='paired'?<div><button onClick={()=>{this.setState({delta:!s.delta});if(!s.delta)this.rows('all');}}>{s.delta?'Скрыть разности':'Показать разности'}</button>
    {s.delta?<details><summary>Сохранить столбец в таблицу</summary><label>Название<input value={s.target} onChange={(e:any)=>this.setState({target:e.target.value,savePreview:null})}/></label><p>Разности будут добавлены ко всем {r.total} строкам в новой версии.</p><button onClick={()=>this.saveDelta(!!s.savePreview)}>{s.savePreview?'Подтвердить сохранение':'Проверить столбец'}</button></details>:null}</div>:null}
    {d?<div className="ig-detail"><strong>{d.subset==='category'?d.level:d.subset==='excluded'?'Исключённые строки':d.subset==='used'?'Использованные строки':'Исходные строки'} · {d.total}</strong><div className="data-scroll"><table><thead><tr><th>№</th>{cols.map(c=><th key={c}>{c}</th>)}<th>{s.delta&&r.mode==='paired'?'Δ / причина':'Причина исключения'}</th></tr></thead><tbody>{d.rows.map((row:any)=><tr key={row.position} className={row.reason?'ig-excluded':'ig-used'}><td>{row.position+1}</td>{cols.map(c=><td key={c}>{exactCell(row.cells[c])}</td>)}<td>{row.reason||(s.delta&&r.mode==='paired'?fmt(row.delta):'—')}</td></tr>)}</tbody></table></div>{d.page>1?<button onClick={()=>this.rows(d.subset,d.page-1,d.level)}>Предыдущие 30</button>:null}{d.page*30<d.total?<button onClick={()=>this.rows(d.subset,d.page+1,d.level)}>Следующие 30</button>:null}</div>:null}
    {r.notes.map((n:string)=><p key={n}>{n}</p>)}<button className="btn primary" onClick={()=>this.download()}>Скачать результат (.txt)</button></section>:null}</fieldset></aside>:null}
   </div>;
 }
}
