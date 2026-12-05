"use strict";
const $ = id => document.getElementById(id);
const state = {experiments: [], preparations: [], capable:false, busy:false};
const escapeText = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const label = {sgs:"SGS",mcmc:"MCMC",pt:"Parallel Tempering"};
async function api(path, body) {
 const response = await fetch(path, body === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const data = await response.json().catch(()=>({detail:response.statusText}));
 if (!response.ok) {
  const detail = Array.isArray(data.detail) ? data.detail.map(e=>`${e.loc?.slice(1).join(".")}: ${e.msg}`).join("; ") : data.detail;
  throw new Error(detail || `Request failed (${response.status})`);
 }
 return data;
}
function message(text,error=false){ $("message").hidden=false;$("message").textContent=text;$("message").className=error?"error":""; }
function option(value,text){ const o=document.createElement("option");o.value=value;o.textContent=text;return o; }
function fill(id,rows,placeholder,describe,selected){const node=$(id);node.replaceChildren(option("",placeholder));rows.forEach(r=>node.append(option(r.id,describe(r))));if(rows.some(r=>r.id===selected))node.value=selected;}
function remember(key,value){try{localStorage.setItem(key,value)}catch{}}
function recalled(key){try{return localStorage.getItem(key)}catch{return null}}
async function loadSaved(prepChoice,expChoice){
 const [p,e]=await Promise.all([api("/preparations"),api("/experiments")]);
 state.preparations=p.preparations;state.experiments=e.experiments;
 const selectedPrep=prepChoice || $("preparation").value || recalled("antarctic.preparation");
 const selectedExp=expChoice || $("experiment").value || recalled("antarctic.experiment");
 fill("preparation",p.preparations,"Select prepared data",r=>`${r.cells.toLocaleString()} cells · ${r.id.slice(0,8)}`,selectedPrep);
 fill("experiment",e.experiments,"Select saved experiment",r=>`${r.name} · ${label[r.method]||r.method} · ${r.id.slice(0,8)}`,selectedExp);
 updatePreparation();updateRunButton();
 if($("experiment").value)await loadRuns();
}
function updatePreparation(){
 const p=state.preparations.find(r=>r.id===$("preparation").value);
 $("prepared-summary").replaceChildren();
 if(!p){$("prepared-summary").textContent="No dataset selected yet.";return;}
 const a=document.createElement("a");a.href=`/preparations/${encodeURIComponent(p.id)}/output`;a.textContent=`Download prepared NetCDF · ${p.cells.toLocaleString()} cells`;
 $("prepared-summary").append(a);remember("antarctic.preparation",p.id);
}
function methodFields(){const method=$("method").value;$("sgs-fields").hidden=method!=="sgs";$("mcmc-fields").hidden=method==="sgs";$("batch-label").hidden=method!=="mcmc";$("round-label").hidden=method!=="pt";$("ladder-label").hidden=method!=="pt";}
function number(id){const v=Number($(id).value);if($(id).value.trim()===""||!Number.isFinite(v))throw new Error(`Enter a valid number for ${id}`);return v;}
function updateRunButton(){ $("experiment").disabled=state.busy;$("refresh").disabled=state.busy; $("run-button").disabled=!$("experiment").value||!state.capable||state.busy; }
function smallPreset(){ $("crop").checked=true;$("bounds").hidden=false;["xmin","ymin","xmax","ymax"].forEach((id,i)=>$(id).value=[-600250,1350250,-590750,1359750][i]);$("method").value="sgs";methodFields();message("Small 20 × 20 subset selected. Prepare it before saving an SGS experiment. Demo parameters are uncalibrated."); }
$("subset-preset").onclick=smallPreset;
$("full-preset").onclick=()=>{$("crop").checked=false;$("bounds").hidden=true;message("Full 500 × 500 source grid selected. Use this preparation for MCMC or Parallel Tempering.");};
$("crop").onchange=()=>$("bounds").hidden=!$("crop").checked;
$("method").onchange=methodFields;
$("vtype").onchange=()=>$("smoothness-label").hidden=$("vtype").value!=="matern";
$("preparation").onchange=updatePreparation;
$("prepare-form").onsubmit=async event=>{
 event.preventDefault();const button=$("prepare-button");button.disabled=true;button.textContent="Preparing…";
 try{const body={dataset_id:$("dataset").value,region_id:$("region").value};if($("crop").checked)body.bbox=["xmin","ymin","xmax","ymax"].map(number);const result=await api("/prepare",body);await loadSaved(result.id);message(`Prepared ${result.cells.toLocaleString()} cells. Select your method and save an experiment.`);}
 catch(error){message(error.message,true)}finally{button.disabled=false;button.textContent="Prepare dataset";}
};
$("experiment-form").onsubmit=async event=>{
 event.preventDefault();const button=$("save-button");button.disabled=true;
 try{const method=$("method").value;const prep=state.preparations.find(p=>p.id===$("preparation").value);if(!prep)throw new Error("Select a prepared dataset first.");if(method==="sgs"&&prep.cells>2500)throw new Error("SGS needs a smaller preparation. Choose ‘Use small SGS demo subset’, then Prepare dataset.");if(method!=="sgs"&&prep.cells!==250000)throw new Error("MCMC/PT need the full grid. Choose ‘Use full MCMC / PT grid’, then Prepare dataset.");
 let parameters;
 if(method==="sgs"){const variogram={major_range:number("major"),minor_range:number("minor"),azimuth:number("azimuth"),sill:number("sill"),nugget:number("nugget"),vtype:$("vtype").value};if(variogram.vtype==="matern")variogram.s=number("smoothness");parameters={radius:number("radius"),num_points:number("neighbors"),variogram};}
 else if(method==="mcmc")parameters={n_iterations:number("iterations"),num_batches:number("batches")};
 else {const parts=$("ladder").value.split(",").map(s=>s.trim());if(parts.some(s=>!s||!Number.isFinite(Number(s))))throw new Error("Enter comma-separated numeric temperatures.");parameters={n_iterations:number("iterations"),rounds:number("rounds"),temperatures:parts.map(Number)};}
 const result=await api("/experiments",{preparation_id:prep.id,name:$("name").value.trim(),method,random_seed:number("seed"),parameters});remember("antarctic.experiment",result.id);await loadSaved(undefined,result.id);message("Experiment saved. Review it below, then choose Run experiment.");$("results").scrollIntoView({behavior:"smooth"});}
 catch(error){message(error.message,true)}finally{button.disabled=false}
};
$("experiment").onchange=async()=>{remember("antarctic.experiment",$("experiment").value);updateRunButton();try{await loadRuns()}catch(e){message(e.message,true)}};
async function loadRuns(){const id=$("experiment").value;if(!id)return;const data=await api(`/experiments/${id}/runs`);const list=$("runs");list.replaceChildren();if(!data.runs.length){list.innerHTML='<p class="empty">No executions yet. This experiment is configured and ready to submit.</p>';$("output").innerHTML='<h3>Ready when you are.</h3><p class="empty">Your settings are saved. Run the experiment to generate real results.</p>';return;}
 data.runs.sort((a,b)=>(b.started_utc||b.run_id).localeCompare(a.started_utc||a.run_id));data.runs.forEach(run=>{const btn=document.createElement("button");btn.type="button";btn.className="run-card";btn.innerHTML=`<strong>${escapeText(run.runtime_type)}</strong><small><span class="badge ${escapeText(run.status)}">${escapeText(run.status)}</span> · ${escapeText(run.run_id.slice(0,8))}</small><small>${escapeText(run.started_utc?new Date(run.started_utc).toLocaleString():"Saved execution")}</small>`;btn.onclick=()=>showRun(id,run);list.append(btn)});showRun(id,data.runs[0]);}
function showRun(id,run){const root=`/experiments/${id}/runs/${run.run_id}/artifacts/`;const s=run.summary||{};const pt=run.runtime_type==="python_parallel_tempering";const sgs=run.runtime_type==="sgs";const metrics=pt?[["Replicas",s.replicas],["Rounds",s.rounds],["Swap attempts",s.swap_attempts]]:sgs?[["Conditioning cells",s.conditioning_cells],["Simulated cells",s.simulated_cells],["Repeatability",s.repeatability_verified?"Verified":"—"]]:[["Proposals",s.attempted],["Accepted",s.accepted],["Final energy",s.energy_final?.toPrecision(6)]];
 const files=["execution.json","provenance.json","request.json","runtime.log"];if(run.status==="completed"){files.push("summary.json");if(s.data_basis)files.push("data_basis.json");if(pt)files.push("round_metrics.csv","round_metrics.json","resolved_launch_config.yaml");else{files.push("result.nc","bed.png","bed.pdf");if(!sgs)files.push("batch_metrics.csv","fingerprint.json");}}
 const basis=s.data_basis;
 const evidence=basis?`<div class="data-basis"><strong>Based on Antarctic repository data</strong><p>${escapeText(basis.source_file)} · ${escapeText(basis.radar_derived_bed_cells.toLocaleString())} radar-derived bed cells in this preparation.</p><p>${escapeText(basis.conditioning_description)}</p>${basis.update_domain_cells!==undefined?`<p>Complete input coverage: ${escapeText(basis.complete_input_cells_in_update_domain.toLocaleString())} / ${escapeText(basis.update_domain_cells.toLocaleString())} update cells. Missing rates are not replaced by zero.</p>`:""}<small>Source metadata partly verified. Predictive accuracy has not been evaluated.</small></div>`:"";
 const out=$("output");out.innerHTML=`<span class="badge ${escapeText(run.status)}">${escapeText(run.status)}</span><h3 style="margin-top:15px">${escapeText(label[sgs?"sgs":pt?"pt":"mcmc"])} execution</h3>${evidence}${run.error?`<p class="empty">${escapeText(run.error)}</p>`:""}${run.status==="completed"?`<div class="stats">${metrics.map(([k,v])=>`<div class="stat"><span>${escapeText(k)}</span><strong>${escapeText(v??"—")}</strong></div>`).join("")}</div>${pt?'<p class="empty">Temperature-exchange metrics are available. Justin’s PT launcher does not export final per-replica bed maps.</p>':`<img alt="Generated bed-elevation map for this execution" src="${root}bed.png">`}`:""}<div class="downloads">${files.map(file=>`<a href="${root}${file}" target="_blank" rel="noopener">${file}</a>`).join("")}</div><details><summary>Run settings & provenance</summary><pre>${escapeText(JSON.stringify(run,null,2))}</pre></details><p class="hint">Prototype output. Scientific references and calibration remain provisional. Smoke-run metrics do not establish accuracy, convergence, or speedup.</p>`;}
$("run-button").onclick=async()=>{const id=$("experiment").value;if(!id||state.busy)return;state.busy=true;updateRunButton();$("busy").hidden=false;const start=Date.now();const clock=setInterval(()=>$("elapsed").textContent=`${Math.floor((Date.now()-start)/1000)}s`,1000);const poll=setInterval(()=>loadRuns().catch(()=>{}),5000);try{const run=await api(`/experiments/${id}/run`,{});await loadRuns();message(run.status==="completed"?"Execution completed. Outputs and provenance are ready below.":"Execution failed. Open runtime.log below for details.",run.status!=="completed");}
 catch(error){message(error.message,true);await loadRuns().catch(()=>{})}finally{clearInterval(clock);clearInterval(poll);state.busy=false;$("busy").hidden=true;updateRunButton();}};
$("refresh").onclick=async()=>{try{await loadSaved();message("Saved preparations, experiments, and runs refreshed.")}catch(e){message(e.message,true)}};
async function initialize(){try{const [health,datasets,regions,capabilities]=await Promise.all([api("/health"),api("/datasets"),api("/regions"),api("/capabilities")]);$("connection").textContent="Backend connected";state.capable=capabilities.scientific_execution;$("dataset").replaceChildren(...datasets.datasets.map(d=>option(d.id,d.name)));$("region").replaceChildren(...regions.regions.map(r=>option(r.region_id,`${r.region_id} · ${r.spacing_m} m grid`)));if(!state.capable)$("execution-note").textContent="Preview mode: preparation and configuration are available. Start the scientific Docker container to enable simulation execution.";await loadSaved();}catch(error){$("connection").textContent="Backend unavailable";message(`Connection failed: ${error.message}`,true)}}
initialize();
