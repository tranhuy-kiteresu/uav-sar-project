"""Generate English scientific plots in the existing project Python environment."""
from pathlib import Path
import sys,json,textwrap
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"docs/report"
SEARCH=ROOT/"data/scenarios_output/assignment_evaluation_20261107_v1"
RISK=ROOT/"data/risk_dataset/processed/operational_v1/20261107T074324_080082Z_50d0dc11"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))

def make_figures(audit,risk):
    """Export English plots from frozen numbers, not by editing raster images."""
    from matplotlib.patches import Rectangle
    plt.rcParams.update({"font.size":11,"font.family":"DejaVu Sans","axes.spines.top":False,"axes.spines.right":False})
    colors=["#64748b","#0f766e"];methods=["m2","belief_search"];names=["Row sweep","Belief search"]
    def save(fig,name,source):
        fig.text(.5,.015,textwrap.fill(source,100),ha="center",fontsize=9)
        fig.tight_layout(rect=(0,.15,1,1));fig.savefig(OUT/"figures"/name,dpi=200,facecolor="white");plt.close(fig)
    fig,ax=plt.subplots(figsize=(7.2,4.3));ax.axis("off");ax.set(xlim=(0,10),ylim=(0,6))
    for x,y,t in [(0,4.8,"Environment and public priorities"),(5.4,4.8,"Current-state mission controller"),(0,3.1,"Search policy and graph connectors"),(5.4,3.1,"Action and return budget checks"),(0,1.4,"Recorded observations and artifacts"),(5.4,1.4,"Offline metrics and Streamlit")]:
        ax.add_patch(Rectangle((x,y),4.5,.75,facecolor="#eef2f6",edgecolor="#334155"));ax.text(x+2.25,y+.375,textwrap.fill(t,28),ha="center",va="center",fontsize=10)
    for a,b in [((4.5,5.2),(5.3,5.2)),((7.6,4.8),(7.6,3.9)),((5.4,3.5),(4.6,3.5)),((2.2,3.1),(2.2,2.2)),((4.5,1.8),(5.3,1.8))]:ax.annotate("",xy=b,xytext=a,arrowprops={"arrowstyle":"->"})
    ax.text(5,.5,"Operational state -> ML class and threshold check -> operator advice",ha="center",fontsize=10)
    save(fig,"word_architecture.png","Source: current project implementation. ML advice is separate from autonomous flight control.")
    groups=audit["primary"]["groups"]
    fig,ax=plt.subplots(figsize=(7.2,4.2));v=[100*groups[m]["mean_victim_found_ratio"] for m in methods];err=[100*groups[m]["sample_std"] for m in methods]
    ax.bar(names,v,yerr=err,capsize=6,color=colors);ax.set(ylim=(0,110),yticks=range(0,101,20),xlabel="Search policy",ylabel="Unique victims detected (%)",title="Victim detection across 30 paired environments")
    for i,n in enumerate(v):ax.text(i,n+err[i]+2,f"{n:.2f}%",ha="center")
    save(fig,"word_search_detection.png","Source: SAR-P12-EVAL, S01 zero wind. Mean plus/minus sample SD across 30 missions; error bars are not confidence intervals.")
    fig,axs=plt.subplots(1,2,figsize=(7.2,4.3))
    for ax,key,title,unit in [(axs[0],"time_s_mean_reached_only","Time to 50% detection","Simulation time (s)"),(axs[1],"energy_wh_mean_reached_only","Energy to 50% detection","Energy (Wh)")]:
        v=[audit["aggregate"][m]["thresholds"]["0.5"][key] for m in methods];ax.bar(["Row sweep","Belief"],v,color=colors);ax.set(title=title,xlabel="Search policy",ylabel=unit,ylim=(0,max(v)*1.2))
        for i,n in enumerate(v):ax.text(i,n+max(v)*.03,f"{n:.2f}",ha="center",fontsize=10)
    save(fig,"word_search_target_cost.png","Source: SAR-P12-EVAL. Means over 30 missions per policy; all 30 pairs reached 50%. Costs stop at detection, before later return travel.")
    keys=list(risk["test_models"])+["rule"]
    for metric,title,name in [("macro_f1","Macro F1 on fixed test missions","word_risk_f1.png"),("critical_recall","Critical recall on fixed test missions","word_risk_critical.png")]:
        fig,ax=plt.subplots(figsize=(7.2,4.1));v=[(risk["test_rule"] if m=="rule" else risk["test_models"][m])[metric] for m in keys]
        ax.bar(["DT","RF","XGBoost","Label rule"],v,color=[colors[0],colors[0],"#b45309","#334155"]);ax.set(ylim=(0,1.13),title=title,xlabel="Model or reference rule",ylabel="Score (0 to 1)")
        for i,n in enumerate(v):ax.text(i,n+.025,f"{n:.3f}",ha="center")
        save(fig,name,"Source: operational-current-state-v1, 60 test missions. XGBoost selected on validation; the reference rule defines the target labels.")
    fig,ax=plt.subplots(figsize=(6.7,5));matrix=np.array(risk["test_models"]["xgboost"]["confusion_matrix"]);im=ax.imshow(matrix,cmap="Blues")
    ax.set(xticks=range(4),yticks=range(4),xticklabels=["Low","Medium","High","Critical"],yticklabels=["Low","Medium","High","Critical"],xlabel="Predicted class",ylabel="Rule-defined target class",title="XGBoost test confusion matrix")
    for i in range(4):
        for j in range(4):ax.text(j,i,str(matrix[i,j]),ha="center",va="center",color="white" if matrix[i,j]>matrix.max()/2 else "black")
    fig.colorbar(im,ax=ax,label="Observation count");save(fig,"word_risk_confusion.png","Source: 3,600 test observations in 60 missions. All 201 missed Critical classifications were predicted High, not necessarily absent warnings.")
    sys.path.insert(0,str(ROOT/"src"));sys.path.insert(0,str(ROOT/"dashboard"))
    from uav_sar.experiments.run_store import read_run
    from presentation import route_figure
    demo=read(OUT/"demo_manifest.json");runs=[read_run(ROOT/demo["runs"][m]["path"]) for m in methods]
    fig=route_figure(*runs);fig.set_size_inches(7.2,6.5);ax=fig.axes[0];ax.set(xlabel="Horizontal position (m)",ylabel="Vertical position (m)",title="First pair 6100: A = row sweep, B = belief")
    trans={"Chuyến A":"A: row sweep","Chuyến B":"B: belief","Chuyến A · về trạm":"A: return","Chuyến B · về trạm":"B: return","Chuyến A · nạn nhân đã phát hiện":"A: detected victims","Chuyến B · nạn nhân đã phát hiện":"B: detected victims","Trạm xuất phát":"Base station"}
    handles,labels=ax.get_legend_handles_labels();from matplotlib.patches import Patch
    extra=[Patch(color=c,label=t) for c,t in [("#f8ddb4","P1: hidden victims"),("#e4ece5","P2: possible victims"),("#f0f4f7","P3: no victims"),("#273b49","Obstacles")]]
    ax.legend(extra+handles,[x.get_label() for x in extra]+[trans.get(t,t) for t in labels],loc="upper center",bbox_to_anchor=(.5,-.12),ncol=3,frameon=False,fontsize=8)
    save(fig,"word_demo_routes.png","Source: first registered pair 6100. Illustrative only, not a substitute for 30-pair inference. Only observed victims are marked.")
    fig,ax=plt.subplots(figsize=(7.2,4.1))
    for i,(run,color) in enumerate(zip(runs,colors)):ax.plot([float(r["time_s"]) for r in run["telemetry"]],[float(r["battery_wh"]) for r in run["telemetry"]],label=names[i],color=color,lw=3 if i==0 else 1.4)
    ax.axhline(16,ls="--",color="#b45309",label="Reserve: 16 Wh");ax.legend(fontsize=9);ax.set(xlabel="Simulation time (s)",ylabel="Battery remaining (Wh)",ylim=(0,84),title="Executed battery histories for pair 6100")
    save(fig,"word_demo_battery.png","Source: SAR-P12-EVAL pair 6100. Nearly overlapping curves reflect shared physics and a similar executed time budget.")


if __name__=="__main__":
    make_figures(read(SEARCH/"collection_audit.json"),read(RISK/"report.json"))
    print("Eight English report figures exported from frozen evidence")
