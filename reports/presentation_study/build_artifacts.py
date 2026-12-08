"""Build exportable figures and a Vietnamese report from verified CSVs only."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def build(directory, destination):
    quality = json.loads((directory/"analysis_quality.json").read_text())
    assert quality["passed"] and quality["archived_paths_replayed"] == 2700
    summary = pd.read_csv(directory/"summary.csv").set_index("config")
    contrast = pd.read_csv(directory/"paired_contrasts.csv").set_index("contrast")
    runs = pd.read_csv(directory/"runs.csv")
    destination.mkdir(parents=True, exist_ok=True)
    figures = destination/"figures"; figures.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,
                         "axes.spines.top":False,"axes.spines.right":False,
                         "savefig.dpi":220,"axes.grid":True,"grid.alpha":.2})
    def save(fig,name):
        fig.text(.5,-.035,"Thí nghiệm bổ sung · 100 seed 300–399 · T = 5.000 ngày thực",ha="center",fontsize=8,color="#475569")
        fig.tight_layout()
        for ext in ("png","pdf","svg"):
            fig.savefig(figures/f"{name}.{ext}",bbox_inches="tight")
        plt.close(fig)
    def err(keys):
        a=summary.loc[keys]
        return a["mean"].to_numpy(),np.stack([a["mean"]-a.ci95_low,a.ci95_high-a["mean"]])

    fig,axes=plt.subplots(1,2,figsize=(11,3.8))
    keys=["meta_phase_replenish","meta_no_order","fixed_arm_0"]
    labels=["Meta: bổ sung khi chờ pha","Meta: không đặt khi chờ","HQL cố định arm 0"]
    mean,error=err(keys)
    axes[0].errorbar(mean,np.arange(3),xerr=error,fmt="o",capsize=4,color="#1d4ed8")
    axes[0].set(yticks=np.arange(3),yticklabels=labels,xlabel="Chi phí/ngày · CI 95% từng mean")
    axes[0].invert_yaxis();axes[0].set_title("So sánh chính sách trên cùng 5.000 ngày")
    axes[1].bar(np.arange(3),summary.loc[keys,"waiting_days"]/5000*100,color=["#64748b","#2563eb","#16a34a"])
    axes[1].set(xticks=np.arange(3),xticklabels=["Meta bổ sung","Meta không đặt","Cố định 0"],ylabel="Ngày chờ / ngày thực (%)")
    axes[1].set_title("Ngày chờ vẫn nằm trong ngân sách")
    save(fig,"01_meta_waiting")

    fig,axes=plt.subplots(1,2,figsize=(11,3.8))
    amplitudes=[0.,.5,1.]
    for h,color in [(1,"#d97706"),(5,"#2563eb")]:
        keys=[f"cyclic_a{a:g}_h{h}" for a in amplitudes]
        mean,error=err(keys)
        axes[0].errorbar(amplitudes,mean,yerr=error,marker="o",capsize=3,label=f"Learner H={h}",color=color)
    for suffix,label,color in [("best_constant","Mức cố định biết phân phối","#9333ea"),("cyclic_dp","DP biết phân phối","#16a34a")]:
        keys=[f"benchmark_balanced_a{a:g}_{suffix}" for a in amplitudes]
        mean,error=err(keys)
        axes[0].errorbar(amplitudes,mean,yerr=error,marker="o",capsize=3,label=label,color=color)
    axes[0].set(xlabel="Biên độ chu kỳ a",ylabel="Chi phí/ngày",xticks=amplitudes,title="Trung bình nhu cầu luôn bằng 6")
    axes[0].legend(fontsize=8)
    d=contrast.loc[[f"cyclic_a{a:g}_h5_minus_h1" for a in amplitudes]]
    axes[1].errorbar(amplitudes,d["mean"],yerr=np.stack([d["mean"]-d.family95_low,d.family95_high-d["mean"]]),marker="o",capsize=4,color="#2563eb")
    axes[1].axhline(0,color="black",lw=1)
    axes[1].set(xlabel="Biên độ chu kỳ a",ylabel="Chi phí H=5 − H=1",xticks=amplitudes,title="CI đồng thời cho nhóm 8 so sánh chính")
    save(fig,"02_cyclicity")

    fig,axes=plt.subplots(1,2,figsize=(11,3.8))
    hs=[1,4,5,6,10]
    keys=[f"declared_{h}" if h != 5 else "meta_no_order" for h in hs]
    mean,error=err(keys)
    axes[0].errorbar(range(5),mean,yerr=error,fmt="o",capsize=4,color="#2563eb")
    axes[0].set(xticks=range(5),xticklabels=hs,xlabel="Chu kỳ khai báo",ylabel="Chi phí/ngày",title="Chu kỳ thật bằng 5")
    axes[0].axvspan(3.65,4.35,color="#16a34a",alpha=.08)
    axes[0].text(4,.02,"10: bội hợp lệ",transform=axes[0].get_xaxis_transform(),ha="center",fontsize=8)
    axes[0].text(.02,.96,f"H=6: {int(summary.loc['declared_6','fallback_runs'])}/100 seed dùng dự phòng",transform=axes[0].transAxes,va="top",fontsize=8)
    axes[1].bar(range(5),summary.loc[keys,"kernel_seconds"],color="#64748b")
    axes[1].set(xticks=range(5),xticklabels=hs,xlabel="Chu kỳ khai báo",ylabel="Giây/lượt · đo mô tả",title="Thời gian lõi trong cùng đợt chạy")
    save(fig,"03_declared_period")

    fig,ax=plt.subplots(figsize=(9.5,3.6))
    checkpoint=np.unique(np.r_[np.arange(50,5001,50),5000])
    for key,label,color in [("meta_no_order","Meta không đặt khi chờ","#2563eb"),("fixed_arm_0","HQL cố định arm 0","#16a34a"),("declared_10","Meta khai báo 10","#9333ea")]:
        curves=[]
        for seed in range(300,400):
            with np.load(directory/"paths"/f"{key}_seed{seed:03d}.npz") as data:
                curves.append(data["cost"].cumsum()[checkpoint-1]/checkpoint)
        curves=np.asarray(curves)
        mean=curves.mean(axis=0);ci=1.98421695*curves.std(axis=0,ddof=1)/10
        ax.plot(checkpoint,mean,label=label,color=color)
        ax.fill_between(checkpoint,mean-ci,mean+ci,color=color,alpha=.12)
    ax.set(xlabel="Ngày thực, bao gồm ngày chờ",ylabel="Chi phí tích lũy / số ngày",title="Đường học · 100 seed xác nhận")
    ax.legend(fontsize=8);save(fig,"04_learning_curves")

    def f(value,digits=4):
        return f"{float(value):.{digits}f}".replace(".",",")
    def esc(text):
        text=str(text)
        for old,new in [("\\",r"\textbackslash{}"),("&",r"\&"),("%",r"\%"),("_",r"\_"),("#",r"\#")]:
            text=text.replace(old,new)
        return text
    def row(values):
        return " & ".join(esc(v) for v in values)+r" \\"+"\n"
    def table(headers,rows,widths):
        return (r"\begin{longtable}{"+"".join(f"p{{{w}cm}}" for w in widths)+"}\n\\toprule\n"+
                row(headers)+"\\midrule\n\\endhead\n"+"".join(row(r) for r in rows)+"\\bottomrule\n\\end{longtable}\n")
    def ci(name,family=True):
        r=contrast.loc[name];prefix="family95" if family else "ci95"
        return f"{f(r['mean'])} [{f(r[prefix+'_low'])}; {f(r[prefix+'_high'])}]"
    def figure(name,caption,width=".97"):
        return ("\\begin{figure}[htbp]\\centering\n"+
                f"\\includegraphics[width={width}\\linewidth]{{figures/{name}.png}}\n"+
                "\\caption{"+esc(caption)+"}\\end{figure}\n")
    def newpage():return "\\clearpage\n"

    content=r"""\documentclass[11pt,a4paper]{article}
\usepackage{fontspec,amsmath,amssymb,booktabs,longtable,graphicx,geometry,hyperref,fancyhdr,xcolor}
\setmainfont{Liberation Serif}\setsansfont{DejaVu Sans}
\geometry{margin=2.1cm}\setlength{\parindent}{0pt}\setlength{\parskip}{5pt}
\hypersetup{colorlinks=true,urlcolor=blue,linkcolor=black}
\pagestyle{fancy}\fancyhf{}\fancyhead[L]{\small HQL và Meta-HQL: thực nghiệm bổ sung}
\fancyhead[R]{\small 01/12/2026}\fancyfoot[C]{\thepage}
\setlength{\headheight}{14pt}\renewcommand{\arraystretch}{1.16}
\setlength{\tabcolsep}{2.5pt}
\begin{document}
{\LARGE\bfseries HQL và Meta-HQL: kết quả bổ sung đủ căn cứ cho bài thuyết trình}\par
{\large 100 seed xác nhận mới, sau cổng replication và kiểm tra mô hình}\par
\textbf{Phạm vi.} Tài liệu này trả lời ba câu hỏi ở mục 6.3--6.5 của dàn ý:
chi phí điều phối/ngày chờ, giá trị của tính chu kỳ và độ nhạy với chu kỳ khai báo.
Nó thay vai trò minh họa chính của các số quick cũ trong phần thí nghiệm bổ sung.
Các kết quả replication đã khớp tác giả và phần lý thuyết vẫn có nguồn riêng.
Quick cũ dùng H=7, sức chứa 32 và tỷ lệ phạt khác; không đọc khác biệt chi phí thô
giữa quick và nghiên cứu mới thành mức cải thiện hiệu suất của thuật toán.

\section{Ba lớp bằng chứng và trình tự kiểm chứng}
\textbf{Replication.} Notebook người học cung cấp khôi phục được 115 asset,
có chứng nhận đã lưu cho 100 seed 0--99 và hai trường hợp Rossmann.
Trong lần làm này, ba đối chiếu toàn trạng thái được chạy mới: giả lập seed 0,
Rossmann không tư vấn và có tư vấn; cả ba khớp chính xác.
Tổng chi phí tương ứng là 4.210,7; 59.801; 56.470.
Đây là ba kiểm tra vừa chạy, không gọi là toàn bộ 100 seed vừa được chạy lại.

\textbf{Thí nghiệm sau replication.} Lõi nguồn được giữ nguyên và có SHA-256
trùng chứng nhận. Profile mở rộng kế thừa các quy ước thực nghiệm, đồng thời
ghi tồn kho vật lý đúng, chỉ dùng doanh số đã quan sát cho HQL và thống kê Meta, và dừng
đúng ngân sách ngày thực. Quy tắc cuối kỳ chỉ cập nhật sau một episode đủ ngày.
Thống kê Meta dùng $r_t^{\mathrm{obs}}=S_t-x_{t+1}=-c_t+D_t$ thay chi phí có nhu cầu ẩn.
Những thay đổi này được khai báo; không gọi profile mở rộng là bản gốc tác giả
hoặc bản triển khai đã chứng nhận đầy đủ thuật toán lý thuyết.

\textbf{Lượt chẩn đoán và xác nhận.} Seed 100--199 phát hiện cập nhật rỗng ở cuối
kỳ và sự nghỉ hoạt động của một số arm cố định. Seed 200--299 kiểm tra profile sửa
đồng hồ; sau đó audit toàn đường thông tin phát hiện thống kê Meta còn dùng nhu cầu
ẩn. Các lượt chẩn đoán được giữ riêng. Sau sửa cả hai vấn đề và ghi rõ chính sách
dự phòng, toàn bộ ma trận được xác nhận trên seed chưa xem 300--399, không chọn
tham số theo kết quả tốt. Bản replication giữ nguyên để vẫn tái hiện đúng nguồn.

\textbf{Lý thuyết.} Reference giải thích phản hồi một phía, cập nhật HQL, bảo toàn
cánh tay tốt và regret dưới các giả định cụ thể. Một kết quả thực nghiệm hữu hạn
không thay thế các điều kiện hoặc chứng minh đó.
"""
    content+=table(["Bằng chứng cuối","Quy mô","Kết quả kiểm tra"],[
        ["Lượt learner",1900,"19 cấu hình × cùng 100 seed"],
        ["Đánh giá benchmark",800,"DP và mức cố định, biết phân phối"],
        ["Phát lại quyết định độc lập",2700,"Đúng tồn kho, chi phí và 5.000 ngày"],
        ["Seed độc lập",100,"300–399; không phải 2.700 seed"],
    ],[5,2.2,8.8])
    content+=newpage()+r"""\section{Thiết kế, công thức và cách đọc khoảng tin cậy}
Mỗi lượt có $T=5.000$ ngày thực, tồn đầu bằng 0, không loại bỏ hàng, lưới mục tiêu
$0;0,1;\ldots;14,9$. Chi phí giữ hàng và thiếu hàng cùng bằng 1. Với $D_t$ là nhu cầu,
thuật toán chỉ quan sát doanh số $S_t$:
\[
S_t=\min(y_t,D_t),\qquad x_{t+1}=(y_t-D_t)^+,\qquad y_t\geq x_t,
\qquad c_t=(y_t-D_t)^++(D_t-y_t)^+=|y_t-D_t|.
\]
Mọi ngày chờ đều có nhu cầu, tồn kho và chi phí. Bước học bị chặn truy cập ngày
chưa quan sát; trên các pilot, dùng doanh số thay nhu cầu đầy đủ vẫn cho cùng
Q, V, tập ứng viên và quyết định. Thay đổi phần nhu cầu tương lai cũng không làm
đổi quyết định trước đó. DP được kiểm tra bằng vét cạn cây quyết định ở bài toán nhỏ.

Trong mỗi so sánh, hai chính sách dùng cùng đường nhu cầu ở seed $i$. Đại lượng chính là
\[
d_i=\frac{1}{T}\sum_{t=1}^{T}\big(c^{A}_{i,t}-c^{B}_{i,t}\big),\quad
\overline d=\frac{1}{100}\sum_{i=1}^{100}d_i,\quad
s_d^2=\frac{1}{99}\sum_{i=1}^{100}(d_i-\overline d)^2.
\]
Với tám so sánh chính, báo khoảng đồng thời Bonferroni ở mức 95\%:
\[
\overline d\ \pm\ t_{99,\,1-0,05/(2\cdot8)}\frac{s_d}{\sqrt{100}}.
\]
Dấu âm nghĩa là chính sách bên trái có chi phí thấp hơn. Khoảng chứa 0 chưa đủ
căn cứ kết luận chiều chênh lệch. Các bảng còn lưu CI từng phép so sánh, bootstrap
ghép cặp 10.000 lần và mean của hai nửa seed; đơn vị lấy mẫu là seed, không phải ngày.
Tám so sánh chính gồm một quy tắc chờ, bốn chu kỳ khai báo và ba mức biên độ.
So sánh từng arm và độ nhạy ngưỡng là phần bổ sung.

\textbf{Tính so sánh.} Ngưỡng, tốc độ học và số bản sao phụ thuộc H theo quy ước
thực nghiệm. Vì vậy, đổi H là đổi cả cấu trúc học và quy tắc phụ thuộc H; kết quả
không tách riêng một hiệu ứng duy nhất của thông tin pha. Mốc DP biết phân phối
có lợi thế thông tin và không được dùng để gọi learner là thất bại chỉ vì còn gap.
"""
    content+=newpage()+r"""\section{Mục 6.3: ngày chờ và chi phí điều phối Meta}
Trên nhu cầu nguồn có chu kỳ thật 5, hai profile Meta chỉ khác hành động khi đang
chờ đúng pha: bổ sung đến trần của arm hoặc không đặt thêm. Cả hai ghi tồn kho
đúng và chịu đủ 5.000 ngày. Đây là phép so ghép cặp về quy tắc chờ, không phải chỉ
so tổng chi phí của những ngày được gắn nhãn chờ.
"""
    names=[("meta_phase_replenish","Meta bổ sung khi chờ pha"),("meta_no_order","Meta không đặt khi chờ"),("fixed_arm_0","HQL cố định arm 0")]
    content+=table(["Cấu hình","Chi phí/ngày","Ngày chờ","Số chuyển"],[
        [label,f(summary.loc[k,"mean"]),f(summary.loc[k,"waiting_days"],2),f(summary.loc[k,"switches"],2)] for k,label in names
    ],[6.6,3.1,3.1,3.2])
    content+="Chênh lệch không đặt trừ bổ sung khi chờ: \\textbf{"+ci("waiting_no_order_minus_replenish")+"} chi phí/ngày; ngoặc vuông là CI đồng thời.\n\n"
    content+=figure("01_meta_waiting","Khoảng tin cậy của từng mean trong hình; kết luận ghép cặp dùng bảng đối chiếu và CI đồng thời.")
    content+=r"""\textbf{Không gọi mọi chênh lệch là phí Meta.} Meta so với một HQL cố định khác
cả lịch phân bổ dữ liệu, khám phá và quyết định. Phép so chỉ xác định hiệu ứng toàn
bộ chính sách trong môi trường này. Chi phí trong ngày chờ cũng không bằng chi
phí tăng thêm do chờ hay switching regret trong định lý. Hai lý do chờ có thể trùng
nhau; CSV lưu riêng số ngày giao nhau và không cộng trùng vào tổng.
"""
    content+=newpage()+r"""\subsection*{Đối chứng arm cố định và giới hạn diễn giải}
Năm arm cố định đều được khai báo trước. Một arm có thể bị loại vì tập ứng viên
không còn phù hợp sau phép chặn. Khi chỉ giữ arm đó, không còn bản sao thay thế;
bộ chạy ghi rõ phần còn lại dùng chính sách không đặt dự phòng. Không bỏ các seed
này và không lấy chi phí dự phòng để tuyên bố Meta thắng một HQL hoạt động liên tục.
"""
    content+=table(["Arm cố định","Seed dùng dự phòng","Ngày dự phòng TB","Chi phí đủ điều kiện"],[
        [w,f"{int(summary.loc[f'fixed_arm_{w}','fallback_runs'])}/100",
         f(summary.loc[f"fixed_arm_{w}","fallback_days"],1),
         f(summary.loc[f"fixed_arm_{w}","mean"]) if summary.loc[f"fixed_arm_{w}","fallback_runs"] == 0 else "Chỉ đọc cùng dự phòng"]
        for w in range(5)], [3.1,4,4.1,4.8])
    c0=contrast.loc["meta_minus_fixed_arm_0"]
    content+="Meta không đặt trừ arm 0: "+ci("meta_minus_fixed_arm_0",False)+" (CI 95\\% của so sánh phụ). "
    content+="Điều này chỉ nói về arm 0 đã khai báo trước và tập nhu cầu đang xét; không chứng minh một chính sách luôn tốt hơn trên mọi môi trường.\n"
    content+=figure("04_learning_curves","Chi phí học theo ngày thực. Dải là CI 95% tại từng checkpoint, không phải dải đồng thời cho toàn bộ đường.")
    content+=r"""\textbf{Liên hệ reference.} Mục 6.5 giải thích chờ chuyển bản sao; mục 6.6--6.7
đặt các hạng này trong phân tích Meta-HQL. Việc Meta có bảo đảm với arm tốt nhất
dưới giả định không đòi hỏi nó luôn thắng một arm đã cố định thuận lợi trong mọi
chân trời hữu hạn. Trình bày điểm này nối phần cơ chế với kết quả thực nghiệm.
"""
    content+=newpage()+r"""\section{Mục 6.4: giá trị của tính chu kỳ}
Giữ trung bình toàn chu kỳ đúng bằng 6 và giữ cùng phân phối nhiễu:
\[
\begin{aligned}
\mu_h&=6+a g_h,\quad g=(5,0,-3,-4,2),\quad a\in\{0;0,5;1\},\\
D_t&=\mu_{t\bmod5}+\varepsilon_t,\quad
\varepsilon_t\sim\operatorname{Unif}\{-1;-0,9;\ldots;1\}.
\end{aligned}
\]
Trung bình pha nhỏ nhất là 2 nên không cần cắt nhu cầu âm; sự thay đổi biên độ
không làm tăng mean chung do phép cắt. Các kịch bản dùng cùng sốc ngẫu nhiên.
So learner khai báo H=5 với H=1; đồng thời so mức tồn cố định tốt nhất biết phân
phối với DP biết phân phối. Hai so sánh trả lời hai câu hỏi khác nhau.
"""
    content+=table(["Biên độ","Learner H=5","Learner H=1","H=5 trừ H=1, CI đồng thời"],[
        [f(a,1),f(summary.loc[f"cyclic_a{a:g}_h5","mean"]),f(summary.loc[f"cyclic_a{a:g}_h1","mean"]),ci(f"cyclic_a{a:g}_h5_minus_h1")]
        for a in amplitudes],[2.1,3,3,7.9])
    content+=figure("02_cyclicity","Tách chi phí học khỏi khoảng cách giữa các lớp chính sách biết phân phối.")
    content+=r"""\textbf{Cách nói.} Khi a=0, không có lợi ích từ việc phân chia các pha có cùng
phân phối; cấu trúc nhiều bản sao vẫn có chi phí học. Với chu kỳ rõ hơn, kiểm tra
dấu và khoảng tin cậy của chênh lệch để xác định lợi ích trong chân trời đã chạy.
Không biến sự khác nhau giữa H=5 và H=1 thành khẳng định về một hiệu ứng pha thuần túy,
vì các công thức phụ thuộc H cũng thay đổi.

\textbf{Liên hệ reference.} Mục 1.1 định nghĩa nhu cầu chu kỳ; mục 3.3 giải thích
regret; mục 11.2--11.3 giải thích thông tin learner được phép nhận. Các số đo ở
đây là thí nghiệm mới, không phải số có sẵn trong phụ lục.
"""
    content+=newpage()+r"""\section{Mục 6.5: độ nhạy với chu kỳ khai báo}
Giữ phân phối nhu cầu nguồn và chu kỳ thật bằng 5. Các giá trị khai báo 1,4,6 ghép
những pha khác phân phối trong mô hình này; 10 là bội hợp lệ của chu kỳ 5.
Giữ cùng số ngày và seed; các công thức phụ thuộc H được tính theo H khai báo.
"""
    period_rows=[]
    for h in (1,4,5,6,10):
        k=f"declared_{h}" if h != 5 else "meta_no_order"
        period_rows.append([h,"Đúng cơ sở" if h == 5 else ("Bội hợp lệ" if h == 10 else "Trộn pha"),
                            f(summary.loc[k,"mean"]),int(summary.loc[k,"fallback_runs"]),
                            "Mốc" if h == 5 else ci(f"declared_{h}_minus_5")])
    content+=table(["H khai báo","Nhóm","Chi phí/ngày","Seed dự phòng","Chênh với H=5, CI đồng thời"],period_rows,[1.4,2.3,2.4,2.1,7.5])
    content+=r"Nếu có seed dự phòng, chi phí tương ứng bao gồm chính sách không đặt sau khi mọi arm bị loại; đọc cùng tỷ lệ này, không diễn giải như learner hoạt động liên tục.\par"+"\n"
    content+=figure("03_declared_period","Bội chu kỳ hợp lệ vẫn có thể tốn thêm chi phí học hữu hạn. Thời gian máy chỉ là phép đo mô tả của lõi đã tối ưu thụ động.")
    content+=r"""\textbf{Cách nói.} H=10 không phải sai định nghĩa chu kỳ. Nó tạo nhiều bản sao
hơn, chia nhỏ dữ liệu và thay các hệ số phụ thuộc H, nên có thể đắt hơn ở T hữu hạn.
H=1,4,6 trong phép thử này là stress test ngoài giả định lặp theo pha khai báo;
không tự áp dụng bảo đảm regret đúng mô hình cho chúng.

\textbf{Liên hệ reference.} Mục 1.1 hỗ trợ phân loại chu kỳ; mục 6.7 cho thấy H
xuất hiện trong chặn regret. Kết quả số hữu hạn không xác nhận một tốc độ tiệm cận.
"""
    content+=newpage()+r"""\section{Độ bền ngưỡng và cách đưa vào bài nói}
Hệ số ngưỡng 1 là cấu hình nguồn được giữ làm mốc; 0,5 và 2 là hai thay đổi đã
khai báo trước. Không lấy cấu hình tốt nhất sau xem số liệu rồi thay vào bản chuẩn.
"""
    content+=table(["Hệ số ngưỡng","Chi phí/ngày","Chênh với 1, CI 95%"],[
        ["0,5",f(summary.loc["confidence_0.5","mean"]),ci("confidence_0.5_minus_1",False)],
        ["1",f(summary.loc["meta_no_order","mean"]),"Mốc"],
        ["2",f(summary.loc["confidence_2","mean"]),ci("confidence_2_minus_1",False)]
    ],[4,4,8])
    content+=r"""Độ nhạy ngưỡng là kết quả của phiên bản thực nghiệm trong môi trường đã chạy.
Nó không xác nhận ngưỡng nhỏ an toàn về lý thuyết hoặc tốt hơn nói chung.

\subsection*{Phân phối nội dung trong bài thuyết trình}
\begin{enumerate}
\item Phần 2--3: giải thích HQL, phản hồi một phía, tập ứng viên, dịch pha và chờ;
đặt bảo đảm cạnh giả định của reference.
\item Phần 4: thiết kế và kết quả tác giả. Phần 5: bản độc lập đã khớp, bằng chứng
trạng thái và bài học kiểm chứng trước khi so sánh hiệu suất.
\item Phần 6.1--6.2: các điều chỉnh trên seed 0--99 đã có trong báo cáo hành trình.
Phần 6.3--6.5: dùng kết quả xác nhận seed 300--399 trong tài liệu này.
\item Phần 7: kết luận có điều kiện: quy trình kiểm chứng tạo mốc tin cậy; lợi ích
của cấu trúc chu kỳ phụ thuộc môi trường và chân trời; chờ và chọn H đều có chi phí.
\end{enumerate}
Trong khoảng 40 phút: tiếp nối 1 phút; HQL 9; Meta-HQL 7; thực nghiệm tác giả 3;
replication 6; bổ sung 10; kết luận 2; còn 2 phút cho chuyển ý/hỏi đáp.
Nếu thiếu thời gian, giữ ba hình 6.3--6.5, chuyển từng arm, ngưỡng, chi tiết
bootstrap và cơ chế dừng cuối kỳ sang hỏi đáp.

\subsection*{Nguồn, phạm vi và cách chạy lại}
Reference người học cung cấp: \emph{Học tăng cường cho quản lý tồn kho có nhu cầu
chu kỳ -- Giải thích bằng tiếng Việt các phụ lục A đến H}, nhất là mục 1.1, 3.3,
4.1--4.3, 6.5--6.7 và 11.2--11.3.
Bài báo: Gong và Simchi-Levi (2024), DOI \href{https://doi.org/10.1287/mnsc.2023.4947}{10.1287/mnsc.2023.4947}.
Notebook nguồn là tệp người học đính kèm, chứa mã độc lập, mã tham chiếu, asset
và chứng nhận. Không chỉnh sửa các tệp gốc tác giả.

Mã mới ở \texttt{experiments/presentation\_study}; mã phân tích ở
\texttt{reports/presentation\_study}; dữ liệu cuối ở
\texttt{results/presentation\_study\_confirmed\_20261201}.
Kế hoạch, source snapshot và SHA-256 được lưu trước mỗi đợt chạy. CSV giữ mọi seed,
các cờ dự phòng, số lần cập nhật, runtime và kiểm tra vật lý. Các đường chi phí
và quyết định đã lưu đủ để tính lại mà không cần huấn luyện lại.

Kết quả chỉ bao phủ các mô hình tổng hợp, lưới và chân trời này. Chưa suy ra hiệu
quả doanh nghiệp, mọi chu kỳ hoặc mọi phân phối; chưa chứng nhận thuật toán lý
thuyết đầy đủ. Chi phí runtime được đo khi chạy bốn tiến trình, có thể nhiễu do
tải máy; không đồng nhất nó với riêng độ phức tạp của tầng bandit.
\end{document}
"""
    tex=destination/"Bao_cao_thuc_nghiem_HQL_MetaHQL_100_seed.tex"
    tex.write_text(content)
    for _ in range(2):
        result=subprocess.run(["xelatex","-no-shell-escape","-interaction=nonstopmode","-halt-on-error",
                               "-output-directory",str(destination),str(tex)],capture_output=True,text=True,cwd=destination)
        if result.returncode:
            raise RuntimeError(result.stdout[-4500:]+result.stderr[-1000:])
    docx=tex.with_suffix(".docx")
    result=subprocess.run(["pandoc",str(tex),"--from=latex","--to=docx","--output",str(docx)],capture_output=True,text=True,cwd=destination)
    if result.returncode:
        raise RuntimeError(result.stderr)
    (destination/"artifact_sources.json").write_text(json.dumps(dict(directory=str(directory),quality=quality,
                        report_pdf=str(tex.with_suffix('.pdf')),report_docx=str(docx)),ensure_ascii=False,indent=2))
    print(str(tex.with_suffix(".pdf")))


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("directory",type=Path);parser.add_argument("destination",type=Path)
    args=parser.parse_args();build(args.directory.resolve(),args.destination.resolve())
