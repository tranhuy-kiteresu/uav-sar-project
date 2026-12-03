"""Create an English Word research report from the retained university template."""
from pathlib import Path
from copy import deepcopy
import hashlib, json, zipfile, sys, textwrap
import statistics
from docx import Document
from docx.shared import Cm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH as ALIGN
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement as E
from docx.oxml.ns import qn
from lxml import etree
ROOT=Path(__file__).resolve().parents[1]
REF=ROOT.parents[1]/"523H0035-523H0013_DACNTT_GK.docx"
OUT=ROOT/"docs/report";QA=ROOT/"results/report_word_qa"
FINAL=OUT/"523H0035-523H0013_DACNTT_Research_Report.docx"
SEARCH=ROOT/"data/scenarios_output/assignment_evaluation_20261107_v1"
RISK=ROOT/"data/risk_dataset/processed/operational_v1/20261107T074324_080082Z_50d0dc11"
REF_SHA="cf9ddddf19961c4cc2345adec17e19773fdd3e166b941f3aa8d7671860aa0b43"
EDITABLE={"word/document.xml","word/_rels/document.xml.rels","word/styles.xml","word/settings.xml","word/footer1.xml","[Content_Types].xml","docProps/core.xml","docProps/app.xml"}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def preserve_package(generated,reference,final):
    """Preserve opaque template parts and merge only registered editable parts."""
    with zipfile.ZipFile(reference) as a,zipfile.ZipFile(generated) as b:
        old={n:a.read(n) for n in a.namelist()};new={n:b.read(n) for n in b.namelist()}
    # Word can renumber new media onto the source media filenames when saving.
    # Relocate colliding new media before restoring protected template bytes.
    for name, data in list(new.items()):
        if name.startswith("word/media/") and name in old and data != old[name]:
            replacement="word/media/report_"+hashlib.sha256(data).hexdigest()[:16]+Path(name).suffix
            new[replacement]=data
            for relname, relbytes in list(new.items()):
                if relname.endswith(".rels"):
                    relroot=etree.fromstring(relbytes);changed=False
                    for relation in relroot:
                        target=relation.get("Target", "")
                        if target in (name.removeprefix("word/"), "/"+name):
                            relation.set("Target", replacement.removeprefix("word/") if not target.startswith("/") else "/"+replacement);changed=True
                    if changed:new[relname]=etree.tostring(relroot,encoding="UTF-8",xml_declaration=True,standalone=True)
    for n,v in old.items():
        if n not in EDITABLE:new[n]=v
    base=etree.fromstring(old["[Content_Types].xml"]);ct=etree.fromstring(new["[Content_Types].xml"])
    seen={(etree.QName(x).localname,x.get("PartName") or x.get("Extension")) for x in ct}
    for x in base:
        if (etree.QName(x).localname,x.get("PartName") or x.get("Extension")) not in seen:ct.append(deepcopy(x))
    new["[Content_Types].xml"]=etree.tostring(ct,encoding="UTF-8",xml_declaration=True,standalone=True)
    temp=Path(final).with_suffix(".tmp.docx")
    with zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED) as z:
        for n,v in new.items():z.writestr(n,v)
    temp.replace(final)
    with zipfile.ZipFile(final) as z:
        for n,v in old.items():
            if n not in EDITABLE:assert z.read(n)==v,n


def field(p,instruction,cached=""):
    for kind in ["begin","instr","separate","text","end"]:
        r=E("w:r")
        if kind in ["begin","separate","end"]:x=E("w:fldChar");x.set(qn("w:fldCharType"),kind)
        elif kind=="instr":x=E("w:instrText");x.set(qn("xml:space"),"preserve");x.text=" "+instruction+" "
        else:x=E("w:t");x.text=cached
        r.append(x);p._p.append(r)
def mr(text):
    r=E("m:r");t=E("m:t");t.text=text;r.append(t);return r
def frac(a,b):
    n=E("m:f");num=E("m:num");den=E("m:den");num.append(mr(a));den.append(mr(b));n.extend([num,den]);return n

def main():
    assert sha(REF)==REF_SHA
    audit=read(SEARCH/"collection_audit.json");risk=read(RISK/"report.json");assert audit["passed"] and risk["selected_model"]=="xgboost"
    assert (OUT/"figures/word_risk_confusion.png").is_file(), "Run scripts/word_report_figures.py first"
    doc=Document(REF);original=list(doc._element.body);boundary=deepcopy(original[94]);last=deepcopy(original[-1]);sample=deepcopy(doc.tables[0]._tbl.find(qn("w:tblPr")))
    ps=doc.paragraphs
    def replace(p,text):
        for x in list(p._p):
            if x.tag!=qn("w:pPr"):p._p.remove(x)
        return p.add_run(text)
    title="AI BASED RISK ASSESSMENT AND UAV TRAJECTORY OPTIMIZATION FOR SEARCH AND RESCUE IN DYNAMIC ENVIRONMENTS"
    for i in [12,44]:r=replace(ps[i],"PROJECT REPORT");r.bold=True;r.font.size=Pt(24)
    for i in [15,47]:
        r=replace(ps[i],title);ps[i].style=doc.styles["Title"];ps[i].alignment=ALIGN.CENTER;r.bold=True;r.font.name="Times New Roman";r.font.size=Pt(20)
    for i in [69,83]:replace(ps[i],"Ho Chi Minh City 2026")
    ps[33].paragraph_format.page_break_before=True
    ps[63].paragraph_format.page_break_before=True
    for i in [18,19,20,50,51,52]:ps[i]._p.getparent().remove(ps[i]._p)
    for x in original[92:]:
        if x.getparent() is not None:x.getparent().remove(x)
    doc._element.body.append(last)
    caps={"Table":0,"Figure":0};figures=[];tables=[];equations=[]
    def p(text="",bold=False):
        x=doc.add_paragraph();r=x.add_run(text);r.bold=bold;x.alignment=ALIGN.JUSTIFY;x.paragraph_format.space_before=Pt(4);x.paragraph_format.space_after=Pt(3);x.paragraph_format.line_spacing=1.07;return x
    def h(text,level=1):
        x=doc.add_paragraph(text,style=f"Heading {level}");x.paragraph_format.keep_with_next=True
        if level==1:x.paragraph_format.page_break_before=True
        return x
    def front(text):
        x=p(text,True);x.alignment=ALIGN.CENTER;x.runs[0].font.size=Pt(16);return x
    def equation(parts,num):
        x=p();x.alignment=ALIGN.CENTER;m=E("m:oMath")
        for a in parts:m.append(mr(a) if isinstance(a,str) else a)
        x._p.append(m);x.add_run("   ("+num+")").font.size=Pt(11);equations.append(num)
    def cap(kind,text):
        caps[kind]+=1;x=p();x.alignment=ALIGN.CENTER if kind=="Figure" else ALIGN.LEFT;x.paragraph_format.keep_with_next=kind=="Table"
        x.add_run(kind+" ");field(x,"SEQ "+kind+r" \* ARABIC",str(caps[kind]));x.add_run("  "+text)
        for r in x.runs:r.font.size=Pt(11);r.bold=kind=="Table"
        (figures if kind=="Figure" else tables).append(text)
    def table(title,headers,rows,widths=None):
        cap("Table",title);t=doc.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
        t._tbl.remove(t._tbl.find(qn("w:tblPr")));t._tbl.insert(0,deepcopy(sample));widths=widths or [16/len(headers)]*len(headers)
        for c,w in zip(t.columns,widths):c.width=Cm(w)
        for i,data in enumerate([headers]+list(rows)):
            row=t.rows[0] if i==0 else t.add_row();rp=row._tr.get_or_add_trPr();rp.append(E("w:cantSplit"))
            if i==0:rp.append(E("w:tblHeader"))
            for j,(cell,value) in enumerate(zip(row.cells,data)):
                cell.width=Cm(widths[j]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER;cell.text=str(value);pr=cell._tc.get_or_add_tcPr();marg=E("w:tcMar")
                for side in ["top","bottom","left","right"]:e=E("w:"+side);e.set(qn("w:w"),"80");e.set(qn("w:type"),"dxa");marg.append(e)
                pr.append(marg)
                if i==0:e=E("w:shd");e.set(qn("w:fill"),"D9E2F3");pr.append(e)
                for par in cell.paragraphs:
                    par.alignment=ALIGN.LEFT if j==0 or len(str(value))>23 else ALIGN.CENTER;par.paragraph_format.space_before=Pt(2);par.paragraph_format.space_after=Pt(2);par.paragraph_format.line_spacing=1.05
                    for run in par.runs:run.font.size=Pt(11);run.bold=i==0
        doc.add_paragraph().paragraph_format.space_after=Pt(1)
    def fig(name,title,source,width=16):
        x=p();x.alignment=ALIGN.CENTER;x.paragraph_format.keep_with_next=True;x.add_run().add_picture(str(OUT/"figures"/name),width=Cm(width));cap("Figure",title);doc.paragraphs[-1].paragraph_format.keep_with_next=True
        x=p("Source: "+source);x.alignment=ALIGN.CENTER
        for r in x.runs:r.font.size=Pt(10);r.italic=True
    def alg(title,steps):table(title,["Step","Operation"],[(i+1,s) for i,s in enumerate(steps)],[1.4,14.6])

    front("ABSTRACT")
    p("This report develops a reproducible two dimensional UAV search and rescue simulator and a separate operational risk advisory component. Hidden victims are placed in priority regions: each connected P1 region contains at least one victim, P2 may contain victims, and P3 contains none but remains traversable. Search target selection is separated from graph routing and shared energy, return and time constraints.")
    p("Thirty paired static, zero wind environments compare row sweeping with an observation updated belief policy. Mean unique victim detection increases from 77.50% to 99.58%. At the common 50% detection target, all pairs reach the target and mean paired time and energy decrease by 243.70 s and 9.72 Wh. Total mission energy increases slightly; the supported conclusion is conditional search efficiency rather than a universal reduction in cost.")
    p("The operational classifier study contains 12,600 synthetic observations from 210 complete missions. XGBoost is selected using validation macro F1 before testing. Its test macro F1 is 0.9174, but Critical recall is 75.06%, with 201 of 806 Critical observations predicted High. These negative results are retained. The label generating rule performs better by construction. The dashboard reports ML rankings, threshold checks and operator recommendations separately; autonomous ML flight control and real aircraft safety are not claimed.")
    p("Keywords: UAV search and rescue; priority regions; A star; genetic algorithm; belief update; operational risk; paired simulation; reproducibility.")
    for front_name,instruction in [("TABLE OF CONTENTS",r'TOC \o "1-2" \h \z'),("LIST OF FIGURES",r'TOC \h \z \c "Figure"'),("LIST OF TABLES",r'TOC \h \z \c "Table"')]:
        doc.add_page_break();front(front_name);field(doc.add_paragraph(),instruction,front_name)
    doc._element.body.insert(len(doc._element.body)-1,boundary)
    h("1 GENERAL OVERVIEW")
    h("1.1 Problem statement and research questions",2)
    p("UAV search must choose observation targets as well as routes. A short flight can return before locating victims. Graph routing [1], [2] and coverage [3] are different tasks under a finite battery and time budget.")
    p("RQ1 asks whether an observation updated belief policy improves unique victim detection and the cost of reaching a common detection level compared with row sweeping. RQ2 asks how accurately Decision Tree, Random Forest and XGBoost reproduce a transparent current operational risk classification, particularly Critical. The second question does not presume that ML improves mission safety.")
    h("1.2 Objectives and assignment scope",2)
    table("Alignment with assignment items 21 to 26",["Item","Implemented scope","Evidence boundary"],[(21,"Flat two dimensional grid","One UAV; fixed altitude per mission"),(22,"P1 contains victims, P2 possible, P3 empty","Hidden positions; P3 remains traversable"),(23,"Target selection and feasible connectors","Heuristic mission optimization"),(24,"Detection and time comparison","30 new paired S01 environments [12]"),(25,"Nine operational risk features","Synthetic mission trajectories [13]"),(26,"Risk ranking, alerts and advice","Operator support, not autonomous M4")],[1.3,7.1,7.6])
    p("The chosen application is victim search. Mine detection, real camera recognition and real aircraft validation are not implemented claims. The project delivers a simulation, persistent experiment history, a read only dashboard and operational advice for a human operator.")
    h("1.3 Research context and contribution",2)
    p("Heuristic graph search [1], shortest path trees [2], planar coverage [3] and evolutionary search [4] provide the algorithmic background. Search theory separates directing search effort from successful target detection [5]. This project combines these ideas under an explicit simulated mission contract; it does not claim a new global optimality theorem.")
    p("Contributions include corrected priorities, shared budgets, reproducible sensing, paired search evidence and transparent ML evaluation. Historical datasets retain their original interpretation.")
    h("2 SYSTEM ARCHITECTURE AND SPECIFICATIONS")
    h("2.1 Layered architecture",2)
    fig("word_architecture.png","Current simulation and reporting architecture","Authors’ implementation and current mission controller.")
    p("The environment owns occupancy, public priorities, weather and events. The UAV executes priced actions and advances the shared clock. Planning uses current observations and pure cost calculations rather than mutating flight state. Integration coordinates actions; evaluation alone may use victim ground truth. The dashboard reads saved artifacts and the risk panel remains advisory.")
    p("The supplied midterm report described a GDevelop prototype and planned exchange files. The current reviewed interface is Streamlit; those historical plans are not treated as completed runtime capabilities. Autonomous ML controlled M4 remains disabled.")
    h("2.2 Shared reference parameters",2)
    table("Parameters for the paired search comparison",["Parameter","Value","Interpretation"],[("Map","40 × 40; 10 m per cell","Connected free space with static obstacles"),("Victims","8 per environment","Hidden fixed positions"),("Search mask","Free P1 and P2 cells","P3 used for transit and return"),("Priority weights","P1 = 3; P2 = 2","P3 excluded from target coverage"),("Battery and reserve","80 Wh; 20% = 16 Wh","Uncalibrated reference assumptions"),("Cruise and scan","5 m/s; 1 s scan dwell","Each move includes sensing"),("Power","150 W cruise; 130 W hover","Simplified power times time model"),("Sensor","Radius 1 cell; P_D = 0.85","Circular footprint; no image detector"),("Deadline","900 s","Action clock; CPU reported separately"),("Main scenario","S01; zero wind","Static policy comparison")],[4.0,4.5,7.5])
    p("Initial sensing keeps the legacy free initial observation. Each move includes a scan even during return. Both methods use these conventions. The values define a controlled simulation, not an operating envelope certified for a particular UAV.")
    h("2.3 Software responsibilities",2)
    table("Core layers and representative modules",["Layer","Responsibility","Module"],[("Environment","Grid, priority and hidden targets","environment/sar_env.py"),("UAV and budget","Action costs, reserve and clock","uav/mission_budget.py"),("Planning","Connectors and target policies","planning/astar.py; belief_search.py"),("Integration","Current state mission coordination","integration/mission_controller.py"),("Risk","Synthetic labels and advisory ML","risk/operational.py"),("Experiments","Persistent artifacts and metrics","experiments/run_store.py"),("Presentation","Offline history and operator advice","dashboard/app.py")],[3.1,6.2,6.7])
    p("The Python implementation uses NumPy, pandas, PyYAML, Matplotlib, scikit-learn, XGBoost, pytest and Streamlit. YAML files store experiment settings. Source hashes and source ZIPs identify collection versions; they do not replace dataset backup or a fully isolated dependency environment.")
    h("3 ALGORITHMS AND SIMULATION WORKFLOW")
    h("3.1 Graph representation and A star",2)
    p("The grid is G = (V, E), where vertices are free cells and edges are valid adjacent moves. Diagonal motion cannot cut blocked corners. Coordinates use (x, y); arrays use [y, x]. Orthogonal and diagonal geometric costs are 1 and square root of 2 grid units. An optional nonnegative penalty uses average endpoint environmental risk.")
    equation(["f(n) = g(n) + h(n)"],"3.1")
    equation(["h(n) = max(dₓ,dᵧ) + (√2 − 1) min(dₓ,dᵧ)"],"3.2")
    equation(["c(u,v) = ℓ(u,v) + λ ",frac("r(u) + r(v)","2")],"3.3")
    p("Here g is accumulated graph cost, h the obstacle free octile lower bound, and λ the configured risk weight. The code function named _chebyshev actually implements this octile expression. Under geometric costs plus nonnegative risk, the lower bound supports minimum cost graph search [1]. If the optional energy model is supplied, h is set to zero, using Dijkstra style ordering [2] rather than an unjustified distance estimate for wind dependent energy.")
    alg("Algorithm 1 Feasible graph connector",["Initialize frontier, costs and parent links at the current cell.","Extract the cell with minimum g + h; stop if it is the goal.","Expand only free neighbors satisfying the corner rule.","Price the declared edge cost and relax improved routes.","Reconstruct the route at success; otherwise return no path when the frontier is exhausted."])
    p("A* optimizes the declared connector cost, not the whole search mission. M2 and GA use A* connectors; belief search builds a Dijkstra tree from the current position. In S01 both use the geometric shortest path contract followed by flight and return pricing. No global energy optimum follows from this choice.")
    h("3.2 Random and row sweep policies",2)
    p("M1 shuffles eligible unscanned targets with its planner seed and connects them through feasible routes. It is a random target order, not an unrestricted random walk or a mathematical lower bound. M2 orders P1/P2 targets in alternating row directions, joins them with A*, and skips cells already covered by the sensor footprint. The greedy demo remains a separately named temporary baseline. Coverage policy and connector search must not be conflated [3].")
    h("3.3 Genetic algorithm waypoint optimization",2)
    p("M3 encodes an ordered waypoint list. Selection, permutation crossover, swap/insert/reverse mutation, elitism and repair search a finite candidate space. Each waypoint pair is decoded with A*. Segment caches include map and risk context. This is an evolutionary heuristic grounded in [4]; the operators and budget execution are project design choices.")
    equation(["F = 0.20Dₙ + 0.10Tₙ + 0.10Eₙ + 0.15Rₙ + 0.45(1 − Cw) + P"],"3.4")
    equation(["Dₙ = ",frac("D","D + 5000 m"),"    Tₙ = ",frac("T","T + 1200 s")],"3.5")
    equation(["Eₙ = ",frac("E","Capacity × (1 − reserve ratio)")],"3.6")
    p("P denotes penalties. Rₙ is mean sampled environmental risk on the executed prefix and return, not an ML prediction. Cw is weighted target coverage. Only the budget feasible executed prefix is scored. Weights are frozen design choices rather than fitted optima. P1 contributes once through coverage, without an extra bonus. The new detection comparison tests M2 versus belief search; its gain is not a new GA or ML benchmark result.")
    alg("Algorithm 2 GA waypoint search",["Initialize valid waypoint lists from eligible target cells.","Decode each candidate through A* and simulate its budget feasible prefix plus return.","Score executed distance, time, energy, mean risk and weighted coverage.","Retain elites, select parents and apply permutation operators with repair.","Repeat to the configured stop condition and decode the best list with the same settings."])
    h("3.4 Belief update and target selection",2)
    p("Public priority priors initialize residual victim belief bᵢ. Hidden target coordinates are not supplied to the policy. Negative observations apply the project’s Bayesian update below; an observed detection removes residual belief at that cell. The distinction between search allocation and detection follows search theory [5], but the specific gain per Wh policy is a project heuristic, not a globally optimal search theorem.")
    equation(["bᵢ(new) = ",frac("bᵢ(old) × (1 − pD)","1 − bᵢ(old) × pD")],"3.7")
    equation(["Gain(q) = pD × Σ bᵢ , i in footprint(q)"],"3.8")
    equation(["Utility(q) = ",frac("Gain(q)","Energy to reach q and scan")],"3.9")
    alg("Algorithm 3 Current state belief search",["Read current position, battery, time and completed observations.","Update residual beliefs from observed packets only.","Build current-position shortest path routes and price their actions.","Reject goals below the gain threshold or outside return and time budgets.","Select maximum feasible gain per Wh with deterministic tie breaking.","Execute actions, keep coverage and detections, and update again; return when no affordable gain remains."])
    p("Beliefs approximate independent cells despite P1 occupancy guarantees and victim separation. Endpoint gain ranks candidates; observations acquired in transit are applied only after execution. Neither the joint target distribution nor the complete future sensing sequence is globally optimized.")
    h("3.5 Energy constraints and termination",2)
    equation(["E(action) = ",frac("Pcruise × tflight + Phover × tscan","3600")," Wh"],"3.10")
    equation(["E(next) + E(return after next) + E(reserve) ≤ Bremaining"],"3.11")
    equation(["tcurrent + tnext + treturn ≤ Tdeadline"],"3.12")
    p("The reference reserve is 16 Wh. Rejected atomic move-plus-scan actions must not create negative battery. The environment is the shared action clock and CPU planning time is separate. Completed means all P1/P2 target cells are covered and the UAV returns to base. Victim detection is an independent outcome, so a mission finding all victims can still be returned_early if coverage is incomplete. Internal fault rule repairs use current position and remaining battery and preserve scanned cells. Autonomous ML M4 is not enabled.")
    h("4 DATA ARCHITECTURE AND OPERATIONAL RISK")
    h("4.1 Persistent run artifacts",2)
    table("Persistent artifacts and their purpose",["Artifact","Information","Purpose"],[("metadata.json","Method, source, seeds, settings and end reason","Traceability and compatible grouping"),("environment.json","Grid, public priorities, ground truth and events","Offline evaluation; hidden positions excluded from planner input"),("telemetry.csv","Time, position, battery, energy, coverage, detections","Offline route and battery reconstruction"),("summary.json","Final state and metrics","End state consistency checks"),("scan_events.jsonl","Footprint and observed detections","Causal discovery and cost audit"),("Operational observations","Current sensor packet and provenance","Offline risk advisory replay"),("trajectory.png","Quick route preview","Illustration, not statistical proof")],[4.3,7.0,4.7])
    p("UTC plus unique suffix run IDs prevent overwriting. Failed and partial records remain visible. Missing ML predictions are null or empty rather than zero. Ground truth can be stored for the evaluator while remaining unavailable to the planner [12].")
    h("4.2 Feature schema and assumed labels",2)
    p("The operational-current-state-v1 target is the maximum severity under explicit current-state rules. It is distinct from the older AI target of sampled environmental exposure over a future 15 s window. Its dataset contains synthetic temporal missions, not 12,600 observations collected entirely from the paired search flights [13].")
    table("Operational inputs and Medium High Critical thresholds",["Observed factor","Unit","Medium / High / Critical"],[("Altitude","m","≥90 / ≥110 / ≥130"),("Controller distance","m","≥1000 / ≥1500 / ≥2000"),("Pressure deviation from altitude reference","Pa","≥300 / ≥700 / ≥1200"),("Temperature","°C","≥35 / ≥42 / ≥50"),("Wind","m/s","≥3 / ≥4 / ≥6"),("Battery remaining","0–1","≤0.40 / ≤0.30 / ≤0.20"),("Battery drain","Wh/s","≥0.07 / ≥0.10 / ≥0.15"),("Motor health","0–1","≤0.90 / ≤0.70 / ≤0.50"),("GPS quality","0–1","≤0.80 / ≤0.50 / ≤0.20")],[6.1,2.2,7.7])
    p("Pressure is observed; deviation from the altitude reference below is derived for labelling. Altitude is fixed per mission. These are assumed simulation thresholds. The guard rejects missing, invalid or older-than-5-second observations; inputs exclude IDs, hidden victims and future labels.")
    equation(["P(h) = 101325 exp(−h/8434.5) Pa"],"4.1")
    h("4.3 Model families and mission partitions",2)
    p("Decision Tree partitions features recursively [6]; Random Forest combines randomized tree predictors [7]; XGBoost builds additive boosted trees [8]. They are comparative classifiers for the same synthetic target, not independently calibrated physical safety models.")
    table("Frozen dataset partition by complete mission",["Partition","Seeds","Missions","Rows"],[("Training","7100–7219",120,7200),("Validation","7300–7329",30,1800),("Test","7600–7659",60,3600),("Total","Disjoint complete missions",210,12600)],[3.5,5.5,3.5,3.5])
    p("Each mission has 60 observations at 10 s intervals. Entire missions are kept in one partition, following the grouped evaluation principle [11]. Part of the initially planned 7400 range was exposed by an early unit fixture, so it remains development data; the replacement official test range was registered before fitting. Later fixtures use separate engineering seeds.")
    p("Principal frozen hyperparameters are listed in Appendix A.")
    h("4.4 Warning and recommendation contract",2)
    p("The final warning is the maximum of ML and threshold classes. Recommendations cite observed conditions, not causal explanations of XGBoost. This advisory issues no flight command. Rules define the labels; their perfect score does not establish aircraft safety.")

    h("5 EXPERIMENTAL DESIGN AND METRICS")
    h("5.1 Controlled search evaluation",2)
    p("SAR-P12-EVAL compares M2 and belief search for each seed 6100–6129. Maps, hidden victims, physics, sensing and budgets are shared. Environment, planner and sensor seeds are separate; matching observation opportunities use keyed sensor draws [12]. Pilot seeds 96010/96011 check collection. The initial recording error remains historical evidence; the corrected pilot passed before evaluation. All 60 evaluation attempts, including early returns, are retained. No seed is replaced. Validation 6200–6229 remains unopened.")
    h("5.2 Search metrics and statistical unit",2)
    equation(["Detection fraction = ",frac("Unique detected victim IDs","Ground truth victim count")],"5.1")
    equation(["Weighted coverage = ",frac("Σ weight(i) × covered(i)","Σ weight(i)")," , i in target mask"],"5.2")
    table("Outcome definitions and interpretation",["Metric","Definition or caveat"],[("Unique detection fraction","Unique detected IDs divided by the evaluator’s true victim count"),("Discovery times","First and 25/50/75/100% detection times; unachieved values stay censored"),("Cost at common target","Distance and Wh at detection, excluding later return travel"),("Total mission cost","Executed distance, action time and Wh including return"),("Coverage","Sensing footprint on free P1/P2; not victim discovery"),("Return with reserve","Reached base with configured reserve under model assumptions")],[5,11])
    p("The statistical unit is the paired environment seed. Dispersion is sample SD across missions; detection differences use the registered paired bootstrap [9]. Intervals cover generator sampling variation, not sensing or physics errors.")
    h("5.3 Classifier metrics and fixed model selection",2)
    equation(["F1(k) = ",frac("2TP(k)","2TP(k) + FP(k) + FN(k)")],"5.3")
    equation(["Macro F1 = ",frac("Σ F1(k)","4"),"    Recall(Critical) = ",frac("TP(Critical)","N(Critical)")],"5.4")
    p("Macro F1 weights the four classes equally [10]. N(Critical) counts all Critical targets. We also report confusion, false alerts and misses by observation, episode and mission; these units are not independent within missions. Model selection is frozen on validation before test, without post-test reselection.")
    h("6 RESULTS AND DISCUSSION")
    h("6.1 Victim detection and mission outcomes",2)
    fig("word_search_detection.png","Victim detection across thirty paired S01 environments","SAR-P12-EVAL [12]; mean and sample SD, not a confidence interval.")
    table("Outcomes over all registered evaluation attempts",["Metric","M2 row sweep","Belief search"],[("Attempted and measured missions","30 / 30","30 / 30"),("Detection mean ± SD","77.50 ± 18.69%","99.58 ± 2.28%"),("Missions finding all 8 victims","8 / 30","29 / 30"),("Target coverage mean ± SD","77.60 ± 14.42%","99.37 ± 1.00%"),("Coverage complete and returned","2 / 30","15 / 30"),("Returned early","28 / 30","15 / 30"),("Returned with reserve","30 / 30","30 / 30")],[8,4,4])
    p("The mean paired detection difference is +22.08 percentage points, with bootstrap 95% interval [15.42, 28.34] percentage points. This supports improved detection in the registered S01 setting. Completion is not inferred from detection alone, and early returns remain in every method’s denominator [12].")
    h("6.2 Cost at a common target and full mission tradeoffs",2)
    fig("word_search_target_cost.png","Time and energy to fifty percent victim detection","SAR-P12-EVAL [12]; means over all 30 pairs, before later return costs.")
    details=read(SEARCH/"search_report.json")["runs"]
    d50={m:statistics.mean(r["discovery_thresholds"]["0.5"]["distance_m"] for r in details if r["method"]==m) for m in ["m2","belief_search"]}
    table("Costs at the common fifty percent detection target",["Metric","M2 mean","Belief mean","Paired difference"],[("Simulation time (s)","450.50","206.80","−243.70"),("Energy (Wh)","17.97","8.25","−9.72"),("Distance (m)",f"{d50['m2']:.2f}",f"{d50['belief_search']:.2f}","−826.49"),("Pairs reaching target","30 / 30","30 / 30","All pairs")],[5.2,3.3,3.3,4.2])
    table("Total executed mission cost including return",["Mean ± SD","M2","Belief search"],[("Distance (m)","3046.26 ± 64.53","3031.33 ± 21.06"),("Simulation time (s)","894.28 ± 17.08","898.40 ± 3.02"),("Energy (Wh)","35.678 ± 0.685","35.810 ± 0.118"),("Cumulative planning CPU (s)","0.042 ± 0.016","5.656 ± 0.695")],[6.4,4.8,4.8])
    p("The common 50% target has lower cost, but whole mission energy increases by approximately 0.132 Wh and action time increases slightly. The candidate uses more of its budget to search. Only 18 pairs both reach 75% and 8 pairs both reach 100%; reached-only averages at those targets do not estimate the unconditional 30-pair effect.")
    p("Planning CPU of 5.656 s is cumulative per mission under two-worker execution. It is not one re-plan latency or a real-device deadline. CPU time is not charged to the simulation action clock. The experiment does not prove GA superiority or an ML controlled mission improvement [12].")
    h("6.3 Operational model comparison",2)
    table("Validation and fixed test classifier results",["Model","Validation F1","Test F1","Critical recall","Critical misses"],[("Decision Tree","0.9149","0.9351","97.15%","23 / 806"),("Random Forest","0.9174","0.9507","97.27%","22 / 806"),("XGBoost selected","0.9283","0.9174","75.06%","201 / 806"),("Label rule","Not selected","1.0000","100.00%","0 / 806")],[4.2,2.7,2.7,3.2,3.2])
    fig("word_risk_f1.png","Operational classification macro F1 on the fixed test set","Operational current state v1 [13]; selection fixed before testing.")
    fig("word_risk_critical.png","Critical recall exposes the selected model limitation","Operational current state v1 [13]; 806 Critical target observations.")
    p("RF scores higher on test than XGBoost, but the validation selected XGBoost model is retained. Changing selection after seeing test would use test as another validation set. The rule reaches 1.0 because it defines the target. These results show no ML advantage over that reference and do not validate aircraft safety [13].")
    h("6.4 Critical errors at three levels",2)
    fig("word_risk_confusion.png","XGBoost fixed test confusion matrix","Operational current state v1 [13]; target rows and predicted columns.")
    table("Selected XGBoost errors and their denominators",["Measure","Result","Meaning"],[("Critical classifications missed","201 / 806","All predicted High, not necessarily absent warnings"),("Critical episodes missed","6 / 74","Contiguous episodes can correlate within missions"),("Critical missions entirely missed","3 / 54","No correct Critical row in those missions"),("False High/Critical on Low/Medium","26 / 1832 = 1.42%","Ranking threshold alert metric"),("Sampled false alert time","260 s","Each row represents 10 s")],[5.4,3.6,7])
    p("It is incorrect to call the 201 errors completely absent warnings, because High may still trigger an alert. They remain failures to assign the required Critical rank. Episodes, observations and missions are different units. Threshold assistance is not pure ML performance; no model controlled mission benefit has been demonstrated.")
    h("6.5 Illustrative first registered mission pair",2)
    fig("word_demo_routes.png","First registered environment pair 6100","SAR-P12-EVAL [12]; A is M2, B is belief search; detected victims only.",15.3)
    fig("word_demo_battery.png","Executed battery histories for pair 6100","SAR-P12-EVAL [12]; common modeled physics and similar mission times.")
    p("The first registered seed is used for illustration, not selected because it is most favorable. M2 finds 5/8 victims at 64% coverage; belief search finds 8/8 at 99.33%. Both are returned_early and return with reserve. This explains the difference between target coverage completion and detection outcome. Statistical inference still uses all 30 pairs.")
    h("7 IMPLEMENTATION VERIFICATION AND REPRODUCIBILITY")
    h("7.1 Recorded verification evidence",2)
    table("Software checks and collection evidence",["Check","Recorded result","Scope"],[("Full simulator/dataset regression","298 passed; 161.91 s","Before final dashboard-only changes"),("Dashboard and risk regression","23 passed; 58.42 s","Recorded UI and advisory regression"),("Research naming regression","19 passed; 63.23 s","Stable study names without dates"),("Collection audit","60 runs; 30 paired worlds","No Python error or replacement seed"),("Action history","17,375 scans; 17,463 telemetry rows","Clock, reserve and cost consistency"),("Real archive UI smoke","60 runs; 17 completed; 60 returned","Warning and packet replay views worked")],[5.2,5.0,5.8])
    p("These are separate recorded checks, not counts to add into a new total. Passing tests establish fixture properties, not mission superiority or real aircraft safety. Construction of this report validates frozen hashes and reads existing evidence without re-running simulation, re-training or opening the locked search validation set.")
    h("7.2 Interfaces and reproducibility boundary",2)
    p("Use configs/assignment.yaml for current M1/M2/M3 demonstrations and configs/experiments_assignment.yaml for the registered paired study. Legacy settings remain for historical reproduction. The Streamlit dashboard selects a cohort before loading its telemetry and names studies by objective and phase. Viewing archived state is not a live aircraft sensor feed.")
    p("Run metadata stores source SHA, seeds and actual settings. Source ZIPs do not contain every dataset and are not off-device backups. Data and models require separate preservation. Re-running the same seeds reproduces an already opened test, not a new independent holdout. Exact artifact locations appear in Appendix A.")
    h("8 CRITICAL EVALUATION AND LIMITATIONS")
    h("8.1 Physical and sensing limitations",2)
    p("The flat map omits terrain occlusion, acceleration, turn radius, rotor dynamics and realistic landing. The constant detection probability is not a camera detector and has no real-image false-positive model. Finding a simulated target is not proof of rescue or ground accessibility. Power times time, free initial sensing and scan-per-move assumptions constrain interpretation of energy results.")
    p("The new paired search evidence is S01 only. Older dynamic rule cohorts have different versions and region rules, so pooling them cannot prove simultaneous corrected P1/P2 search and arbitrary dynamic effectiveness. Return routes and wind costs are not globally energy optimized, and alternative landing sites are not established.")
    h("8.2 Statistical and algorithmic limitations",2)
    p("Thirty paired environments support a conditional simulation result. Telemetry rows are not independent. Bootstrap intervals omit uncertainty from wrong physics or sensing assumptions. Reached-only target costs can be biased when some missions fail to reach a target. The configured victim count and constrained priority occupancy are assumptions that may be unavailable in real search.")
    p("Independent cell beliefs ignore the full joint victim distribution. Endpoint gain ranking does not optimize the complete future observation sequence. A* graph optimality, GA fitness, belief search performance and ML ranking are distinct claims; none proves global optimality of the constrained full mission.")
    h("8.3 Operational ML limitations",2)
    p("The target is rule-defined, making the rule an oracle for learning fidelity. Whole-mission partitions prevent row leakage but use the same synthetic generator. Missions mostly vary one factor, not all coupled failures. Pressure and altitude are synthetically related, motor health is an abstract index, and probability outputs are uncalibrated class probabilities rather than accident rates.")
    p("The selected model’s Critical errors remain a negative result. Causes such as feature interactions or distribution effects require further controlled analysis; no untested cause is asserted. The rule and ML can both miss hazards absent from the observed features or label design. Keep the advisory role, do not reselect using test, and do not attribute threshold protection to pure ML.")
    h("9 CONCLUSION")
    p("The project implements flat-map priority search, shared return budgeting, persistent experiments and an operational risk advisory interface. Paired evidence supports increased victim discovery and lower cost to a common 50% detection target for belief search versus M2 in S01. The slight increase in full mission energy is retained as a tradeoff.")
    p("The ML pipeline compares three models using complete mission partitions and validation-first selection. The selected XGBoost model misses a substantial fraction of Critical rankings and does not surpass the label rule. Those results are not replaced by a favorable post-test choice. Contributions are reproducible conditional findings and a clear distinction between implemented functions and validated effectiveness.")
    p("Before submission on the revised 3 December 2026 deadline, the authors should check institutional format requirements, rehearse the presentation and verify an off-device restore of source, datasets and models. No aircraft readiness, autonomous M4 success, complete rescue capability or universally optimal trajectory is claimed.")
    h("REFERENCES")
    refs=read(OUT/"references_ieee.json")
    for ref in refs:
        x=p(f"[{ref['number']}] {ref['authors']}, “{ref['title']},” {ref['publication']}.");x.alignment=ALIGN.LEFT;x.paragraph_format.first_line_indent=Cm(-.7);x.paragraph_format.left_indent=Cm(.7)
        if ref['url']:
            rel=x.part.relate_to(ref['url'],"http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",is_external=True);link=E("w:hyperlink");link.set(qn("r:id"),rel);r=E("w:r");t=E("w:t");t.set(qn("xml:space"),"preserve");t.text=" "+ref['url'];r.append(t);link.append(r);x._p.append(link)
    h("APPENDIX A EVIDENCE AND REPRODUCTION")
    p("Datasets [12] and [13] are unpublished project artifacts. The paths below are relative to the repository root. Their manifests identify source, settings and frozen evaluation outputs.")
    p("Search archive: data/scenarios_output/assignment_evaluation_20261107_v1/")
    p("Operational archive: data/risk_dataset/processed/operational_v1/20261107T074324_080082Z_50d0dc11/")
    table("Evidence file responsibilities",["File","Purpose"],[("Search manifest.json","Registered methods, seeds, settings and source ZIP"),("Search search_report.json","Detection statistics and paired bootstrap interval"),("Search collection_audit.json","Audited counts, aggregates and common-target effects"),("Operational report.json","Validation selection and fixed test metrics"),("Operational models/test_predictions.csv","Per-observation model predictions"),("Operational test_mission_audit.json","Independent mission support and Critical misses"),("docs/report/evidence_manifest.json","Frozen input hashes for the source analysis"),("docs/report/word_report_validation.json","Word build, template and visual QA record")],[7,9])
    table("Principal classifier hyperparameters",["Model","Settings"],[("Decision Tree","Maximum depth 12; minimum leaf samples 3"),("Random Forest","120 trees; depth 14; minimum leaf samples 2"),("XGBoost","140 estimators; depth 4; learning rate 0.08"),("Selection","Random state 20261107; maximum validation macro F1")],[4.2,11.8])
    p("Commands below read saved history or a saved run; they do not generate a new evaluation cohort.")
    for cmd in ["python -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501","python -B scripts/inspect_run.py <saved_run_directory>"]:
        x=p(cmd);x.alignment=ALIGN.LEFT
        for r in x.runs:r.font.name="Consolas";r.font.size=Pt(10)
    p("Historical source ZIPs must remain associated with their collection versions. A newer report or source snapshot must not silently replace them. Dataset and model directories are backed up separately with their manifests.")
    h("APPENDIX B READING THE DEMONSTRATION")
    p("Select SAR-P12-EVAL and the first environment, seed 6100 or Map 01 in ascending seed order. Compare M2 as A and belief search as B. The example shows 5/8 versus 8/8 victims while both missions remain returned_early. Use the aggregate results rather than one demonstration as evidence of effectiveness.")
    p("In the operational panel, inspect the ML class, threshold class and final warning separately. Motor health zero illustrates advice, not a physical emergency landing test. Read the actual ML output rather than scripting a favorable prediction. If the web fails, show saved routes, battery curves and classifier results as explicitly identified offline evidence.")
    p("The presentation script proposes twelve minutes and covers questions about mission optimization, rule-defined labels, test selection and completion semantics. Spoken timing, author confirmation and backup restoration remain practical checks for the presenters.")
    for section in doc.sections:
        for par in section.footer.paragraphs:
            for r in par.runs:
                if "Trang" in r.text:r.text=r.text.replace("Trang","Page")
    u=doc.settings.element.find(qn("w:updateFields"))
    if u is None:u=E("w:updateFields");doc.settings.element.append(u)
    u.set(qn("w:val"),"true");doc.core_properties.title=title;doc.core_properties.subject="Current algorithms, paired search evidence and operational risk evaluation"
    QA.mkdir(parents=True,exist_ok=True);intermediate=QA/"word_report_generated.docx";doc.save(intermediate);preserve_package(intermediate,REF,FINAL)
    assert sha(REF)==REF_SHA
    for name,expected in read(OUT/"evidence_manifest.json")["input_sha256"].items():assert sha(ROOT/name)==expected,name
    validation={"reference":str(REF),"reference_sha256":REF_SHA,"output":str(FINAL),"output_sha256":sha(FINAL),"language":"English","chapters":9,"tables":len(tables),"figures":len(figures),"equations":len(equations),"references":len(refs),"figure_captions":figures,"table_captions":tables,"source_data_unchanged":True,"field_refresh_pending":True,"render_qa_pending":True}
    (OUT/"word_report_validation.json").write_text(json.dumps(validation,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({k:validation[k] for k in ["output","tables","figures","equations","references"]},ensure_ascii=True))

if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8");main()
