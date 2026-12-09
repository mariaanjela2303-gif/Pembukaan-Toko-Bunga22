"""Sistem Manajemen Proyek berbasis PERT, CPM, dan Gantt Chart (Streamlit)."""
import copy, html, io, json, os, textwrap
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import engine as E

st.set_page_config(page_title="Manajemen Proyek Toko Bunga", page_icon="🌷", layout="wide")
DATA = "data/proyek.json"
ROSE, SAGE, SOFT = "#b8456b", "#a9c7b6", "#f9e9ef"

st.markdown("""<style>
[data-testid="stSidebar"]{background:linear-gradient(180deg,#1f6b4d,#0f3d2b);border-right:3px solid #d9a93b}
[data-testid="stSidebar"] *{color:#fff}
[data-testid="stSidebar"] div[role="radiogroup"]{gap:10px}
[data-testid="stSidebar"] div[role="radiogroup"] label{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:10px 14px;width:100%}
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked){background:rgba(217,169,59,.22);border-color:#d9a93b}
[data-testid="stSidebar"] [data-baseweb="select"] *{color:#27302b !important;-webkit-text-fill-color:#27302b !important}
.block-container{padding-top:2rem;max-width:1150px}
</style>""", unsafe_allow_html=True)


# ---------- penyimpanan ----------
def save():
    os.makedirs("data", exist_ok=True)
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump({"proj": st.session_state.proj, "acts": st.session_state.acts}, f, ensure_ascii=False, indent=1)


def load_default():
    st.session_state.proj = copy.deepcopy(E.DEFAULT_PROJ)
    st.session_state.acts = copy.deepcopy(E.DEFAULT_ACTS)
    st.session_state.sim = None


if "acts" not in st.session_state:
    try:
        with open(DATA, encoding="utf-8") as f:
            d = json.load(f)
        st.session_state.proj, st.session_state.acts, st.session_state.sim = d["proj"], d["acts"], None
    except Exception:
        load_default()

P, A = st.session_state.proj, st.session_state.acts
unit = P["unit"]
errs = E.validate(A)
C = E.cpm(A) if not errs else None
PT = E.pert(A, P["target"]) if C else None


# ---------- tabel & grafik ----------
def tgl(v):
    return (date.fromisoformat(P["start"]) + timedelta(days=v * (7 if unit == "minggu" else 1))).strftime("%d-%m-%Y")


def pstr(c):
    return [" → ".join(p) for p in c["paths"]]


def cpm_df(c):
    return pd.DataFrame([{"Aktivitas": f'{r["id"]} {r["name"]}', "Durasi": r["D"], "ES": r["ES"], "EF": r["EF"],
                          "LS": r["LS"], "LF": r["LF"], "Slack": r["Slack"],
                          "Status": "Kritis" if r["Kritis"] else "Non-kritis"}
                         for r in sorted(c["rows"], key=lambda r: r["id"])])


def pert_df(pt):
    return pd.DataFrame([{"Aktivitas": f'{r["id"]} {r["name"]}', "a": r["a"], "m": r["m"], "b": r["b"],
                          "TE": r["te"], "Varians": r["var"], "SD": r["sd"],
                          "Status": "Kritis" if r["Kritis"] else "Non-kritis"}
                         for r in sorted(pt["P"]["rows"], key=lambda r: r["id"])])


def pert_summary_df(pt):
    return pd.DataFrame([("Jalur kritis PERT", " → ".join(pt["path"])), ("TE proyek", f'{pt["te"]:.2f} {unit}'),
                         ("Varians proyek", f'{pt["var"]:.3f}'), ("SD proyek", f'{pt["sd"]:.3f}'),
                         ("Target (T)", f'{pt["target"]:g} {unit}'), ("Nilai Z", f'{pt["z"]:.2f}'),
                         ("Probabilitas selesai ≤ T", f'{pt["prob"] * 100:.2f}%')], columns=["Keterangan", "Nilai"])


def show(df):
    hl = lambda r: [f"background-color:{SOFT};color:#27302b"] * len(r) if r.get("Status") == "Kritis" else [""] * len(r)
    st.dataframe(df.style.apply(hl, axis=1).format(precision=2), hide_index=True)


def sim_df(b, a):
    rows = []
    for i in sorted(a["m"]):
        x, y = b["m"][i], a["m"][i]
        rows.append({"Aktivitas": f'{i} {y["name"]}', "Mulai awal": x["ES"], "Mulai baru": y["ES"],
                     "Selesai awal": x["EF"], "Selesai baru": y["EF"], "Slack awal": x["Slack"],
                     "Slack baru": y["Slack"], "Status awal": "Kritis" if x["Kritis"] else "Non-kritis",
                     "Status baru": "Kritis" if y["Kritis"] else "Non-kritis"})
    return pd.DataFrame(rows)


def gantt_fig(c, title):
    rows = sorted(c["rows"], key=lambda r: (r["ES"], r["id"]))
    lab = [f'{r["id"]} · {r["name"]}' for r in rows]
    fig = go.Figure()
    fig.add_bar(y=lab, x=[r["Slack"] for r in rows], base=[r["EF"] for r in rows], orientation="h",
                marker_color="#e3dfd8", name="Slack", hoverinfo="skip")
    for crit, col, nm in ((True, ROSE, "Kritis"), (False, SAGE, "Non-kritis")):
        s = [r for r in rows if r["Kritis"] == crit]
        fig.add_bar(y=[f'{r["id"]} · {r["name"]}' for r in s], x=[r["D"] for r in s], base=[r["ES"] for r in s],
                    orientation="h", marker_color=col, name=nm, text=[r["D"] for r in s], textposition="inside",
                    customdata=[[r["ES"], r["EF"], r["Slack"]] for r in s],
                    hovertemplate="Mulai %{customdata[0]} · Selesai %{customdata[1]} · Slack %{customdata[2]}<extra></extra>")
    fig.add_vline(x=P["target"], line_dash="dash", line_color="#6f7872", annotation_text="Target")
    fig.update_layout(title=title, barmode="overlay", height=60 + 34 * len(rows), margin=dict(l=10, r=10, t=50, b=10),
                      yaxis=dict(autorange="reversed"), xaxis=dict(title=f"Waktu ({unit})", dtick=max(1, round(c["T"] / 18))),
                      legend=dict(orientation="h", y=-0.12))
    return fig


def gantt_png(c, title=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = sorted(c["rows"], key=lambda r: (r["ES"], r["id"]))
    fig, ax = plt.subplots(figsize=(9, 0.38 * len(rows) + 1.2))
    for k, r in enumerate(rows):
        ax.barh(k, r["D"], left=r["ES"], color=ROSE if r["Kritis"] else SAGE)
        if r["Slack"] > 0:
            ax.barh(k, r["Slack"], left=r["EF"], color="#e3dfd8", height=0.3)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([f'{r["id"]} {r["name"][:28]}' for r in rows], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel(f"Waktu ({unit}); merah = kritis, abu = slack")
    ax.grid(axis="x", alpha=0.3)
    if title:
        ax.set_title(title, fontsize=10)
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf, 9 / (0.38 * len(rows) + 1.2)


def gantt_png_bytes(c, title=None):
    return gantt_png(c, title)[0].getvalue()


SC_NAMES = {1: "Perpanjang aktivitas non-kritis", 2: "Perpanjang aktivitas kritis", 3: "Percepat aktivitas kritis"}


def sim_note(S):
    """Teks analisis satu skenario (CPM: durasi proyek; PERT: ditambah probabilitas target)."""
    t = E.sim_text(S["before"], S["after"], S["id"], S["delta"])
    if S["method"] == "PERT":
        t += (f" (Metode PERT: perubahan diterapkan pada a, m, b.) Probabilitas selesai dalam target "
              f"{S['pb']['target']:g} menjadi {S['pa']['prob'] * 100:.1f}% dari {S['pb']['prob'] * 100:.1f}%.")
    return t


def sim_title(S):
    return f"{S['method']} - Skenario {S['sc']}: {SC_NAMES[S['sc']]}"


def sim_summary_df(done):
    """Ringkasan semua skenario simulasi yang sudah dijalankan (satu baris per metode dan skenario)."""
    rows = []
    for k in sorted(done):
        S = done[k]
        b, a = S["before"], S["after"]
        pert_m = S["method"] == "PERT"
        rows.append({"Metode": S["method"], "Skenario": f"{S['sc']}. {SC_NAMES[S['sc']]}", "Aktivitas": S["id"],
                     "Perubahan": S["delta"], "Durasi awal": round(b["T"], 2), "Durasi baru": round(a["T"], 2),
                     "Selisih": round(a["T"] - b["T"], 2),
                     "Kritis awal": sum(r["Kritis"] for r in b["rows"]),
                     "Kritis baru": sum(r["Kritis"] for r in a["rows"]),
                     "P awal": f"{S['pb']['prob'] * 100:.1f}%" if pert_m else "-",
                     "P baru": f"{S['pa']['prob'] * 100:.1f}%" if pert_m else "-",
                     "Jalur kritis baru": " | ".join(pstr(a))})
    return pd.DataFrame(rows)


def dot(c, is_pert=False):
    m = c["m"]
    s = ['digraph G{rankdir=LR;nodesep=.35;ranksep=.8;bgcolor="transparent";node[shape=plain,fontname="Helvetica"];'
         'edge[color="#8a928d",arrowsize=.8];',
         'S[label="Mulai",shape=ellipse,style=filled,fillcolor="#e8f1ec",color="#7da58f"];',
         'F[label="Selesai",shape=ellipse,style=filled,fillcolor="#e8f1ec",color="#7da58f"];']
    for r in c["rows"]:
        col, bg = (ROSE, SOFT) if r["Kritis"] else ("#9aa59e", "#ffffff")
        name = "<BR/>".join(html.escape(t) for t in textwrap.wrap(r["name"], 18))
        extra = f' · SD {r["sd"]:.2f}' if is_pert else ""
        mid = f'<B>{r["id"]}</B><BR/>{name}<BR/>{"TE" if is_pert else "D"} = {r["D"]:.2f}{extra}'
        s.append(f'{r["id"]}[label=<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="5" COLOR="{col}" BGCOLOR="{bg}">'
                 f'<TR><TD>{r["ES"]:g}</TD><TD ROWSPAN="2">{mid}</TD><TD>{r["EF"]:g}</TD></TR>'
                 f'<TR><TD>{r["LS"]:g}</TD><TD>{r["LF"]:g}</TD></TR></TABLE>>];')
        for p in r["pred"]:
            crit = m[p]["Kritis"] and r["Kritis"] and abs(m[p]["EF"] - r["ES"]) < 1e-6
            s.append(f'{p}->{r["id"]}' + (f'[color="{ROSE}",penwidth=2.6];' if crit else ";"))
        if not r["pred"]:
            s.append(f'S->{r["id"]};')
        if not c["succ"][r["id"]]:
            s.append(f'{r["id"]}->F;')
    return "".join(s) + "}"


def need():
    if errs:
        st.error("Data aktivitas belum valid:\n\n" + "\n".join(f"- {e}" for e in errs))
        return False
    return True


# ---------- halaman ----------
def p_dashboard():
    st.title(P["name"])
    st.caption(P["desc"])
    if not need():
        return
    c = st.columns(5)
    c[0].metric("Jumlah aktivitas", len(A))
    c[1].metric(f"Durasi CPM ({unit})", f'{C["T"]:g}')
    c[2].metric("Aktivitas kritis", sum(r["Kritis"] for r in C["rows"]))
    c[3].metric(f"TE PERT ({unit})", f'{PT["te"]:.2f}')
    c[4].metric(f"P(selesai ≤ {P['target']:g})", f'{PT["prob"] * 100:.1f}%')
    st.subheader("Jalur kritis")
    for p in pstr(C):
        st.success(p)
    st.caption(f'Mulai {P["start"]} · target {P["target"]:g} {unit} · '
               + ("jadwal CPM masih dalam target." if C["T"] <= P["target"] else "jadwal CPM melewati target."))


def p_proyek():
    st.title("Manajemen Proyek")
    with st.form("proj"):
        c1, c2 = st.columns(2)
        pid = c1.text_input("ID proyek", P["id"])
        name = c2.text_input("Nama proyek", P["name"])
        desc = st.text_area("Deskripsi", P["desc"])
        c3, c4, c5 = st.columns(3)
        start = c3.date_input("Tanggal mulai", date.fromisoformat(P["start"]))
        target = c4.number_input("Target penyelesaian", min_value=0.1, value=float(P["target"]), step=1.0)
        un = c5.selectbox("Satuan waktu", ["hari", "minggu"], index=["hari", "minggu"].index(P["unit"]))
        if st.form_submit_button("Simpan proyek"):
            if not pid.strip() or not name.strip():
                st.error("ID dan nama proyek wajib diisi.")
            else:
                P.update(id=pid.strip(), name=name.strip(), desc=desc, start=start.isoformat(), target=target, unit=un)
                save()
                st.success("Data proyek disimpan.")
                st.rerun()
    st.subheader("Cadangan data")
    st.download_button("Unduh data proyek (JSON)", json.dumps({"proj": P, "acts": A}, ensure_ascii=False, indent=1),
                       "proyek.json", "application/json")
    up = st.file_uploader("Muat data dari JSON", type="json")
    if up and st.button("Muat file ini"):
        try:
            d = json.load(up)
            st.session_state.proj, st.session_state.acts, st.session_state.sim = d["proj"], d["acts"], None
            save()
            st.rerun()
        except Exception:
            st.error("File JSON tidak valid.")
    if st.button("Kembalikan data contoh"):
        load_default()
        save()
        st.rerun()


def p_aktivitas():
    st.title("Data Aktivitas")
    df = pd.DataFrame([{"ID": x["id"], "Aktivitas": x["name"], "Predecessor": ",".join(x["pred"]),
                        "Durasi CPM": x["d"], "a": x["a"], "m": x["m"], "b": x["b"]} for x in A])
    ver = st.session_state.get("ver", 0)
    ed = st.data_editor(df, num_rows="dynamic", hide_index=True, key=f"ed{ver}")
    st.caption("Predecessor ditulis dipisah koma, contoh: B,C. Kosongkan untuk aktivitas awal. Klik + di bawah tabel untuk menambah baris.")
    if st.button("Simpan perubahan"):
        new = []
        for _, r in ed.iterrows():
            if not str(r["ID"] or "").strip() and not str(r["Aktivitas"] or "").strip():
                continue
            num = lambda v: float(v) if pd.notna(v) else float("nan")
            new.append(dict(id=str(r["ID"] or "").strip().upper(), name=str(r["Aktivitas"] or ""),
                            pred=E.parse_pred(r["Predecessor"]), d=num(r["Durasi CPM"]),
                            a=num(r["a"]), m=num(r["m"]), b=num(r["b"])))
        e = E.validate(new)
        if e:
            for x in e:
                st.error(x)
        else:
            st.session_state.acts = new
            st.session_state.sim = None
            st.session_state.ver = ver + 1
            save()
            st.success("Aktivitas disimpan. Semua hasil dihitung ulang.")
            st.rerun()
    if errs:
        need()

    st.subheader("Tambah aktivitas")
    with st.form("tambah", clear_on_submit=True):
        c = st.columns([1, 3, 2])
        nid = c[0].text_input("ID")
        nname = c[1].text_input("Nama aktivitas")
        npred = c[2].text_input("Predecessor (contoh: B,C)")
        c = st.columns(4)
        nd = c[0].number_input("Durasi CPM", value=1.0, step=1.0)
        na = c[1].number_input("a (optimistis)", value=1.0, step=1.0)
        nm = c[2].number_input("m (paling mungkin)", value=1.0, step=1.0)
        nb = c[3].number_input("b (pesimistis)", value=1.0, step=1.0)
        if st.form_submit_button("Tambah aktivitas"):
            new_act = dict(id=nid.strip().upper(), name=nname.strip(), pred=E.parse_pred(npred),
                           d=nd, a=na, m=nm, b=nb)
            if not new_act["id"] or not new_act["name"]:
                st.error("ID dan nama aktivitas wajib diisi.")
            else:
                e = E.validate(A + [new_act])
                if e:
                    for x in e:
                        st.error(x)
                else:
                    st.session_state.acts = A + [new_act]
                    st.session_state.sim = None
                    st.session_state.ver = ver + 1
                    save()
                    st.toast(f"Aktivitas {new_act['id']} ditambahkan.")
                    st.rerun()
    st.caption("Simpan dulu perubahan di tabel sebelum menambah aktivitas baru.")

    st.subheader("Hapus aktivitas")
    c1, c2 = st.columns([2, 1])
    did = c1.selectbox("Pilih aktivitas", [x["id"] for x in A], label_visibility="collapsed") if A else None
    if c2.button("Hapus aktivitas") and did:
        users = [x["id"] for x in A if did in x["pred"]]
        if users:
            st.error(f"Aktivitas {did} masih menjadi predecessor: {', '.join(users)}. Ubah predecessor-nya dulu.")
        else:
            st.session_state.acts = [x for x in A if x["id"] != did]
            st.session_state.sim = None
            st.session_state.ver = ver + 1
            save()
            st.rerun()


def p_net():
    st.title("Jaringan Proyek")
    if not need():
        return
    st.caption("Sudut node: ES (kiri atas), EF (kanan atas), LS (kiri bawah), LF (kanan bawah). Panah dan node merah muda = jalur kritis.")
    t1, t2 = st.tabs(["Jaringan CPM", "Jaringan PERT"])
    with t1:
        st.graphviz_chart(dot(C))
        st.caption("Jalur kritis CPM: " + " | ".join(pstr(C)) + f" · total {C['T']:g} {unit}")
    with t2:
        st.graphviz_chart(dot(PT["P"], True))
        st.caption("Jalur kritis PERT: " + " | ".join(pstr(PT["P"])) + f" · total {PT['te']:.2f} {unit}")
        if pstr(C) == pstr(PT["P"]):
            st.success("Jalur kritis PERT sama dengan CPM.")
        else:
            st.warning("Jalur kritis PERT berbeda dari CPM karena TE memakai rata-rata tertimbang a, m, b, bukan durasi tetap.")


def p_cpm():
    st.title("Analisis CPM")
    if not need():
        return
    show(cpm_df(C))
    st.subheader("Ringkasan CPM")
    st.dataframe(pd.DataFrame([("Durasi proyek", f'{C["T"]:g} {unit}'), ("Jalur kritis", " | ".join(pstr(C))),
                               ("Jumlah aktivitas kritis", f'{sum(r["Kritis"] for r in C["rows"])} dari {len(A)}')],
                              columns=["Keterangan", "Nilai"]), hide_index=True)
    st.caption("Forward pass: ES = maks EF predecessor, EF = ES + D. Backward pass: LF = min LS successor, LS = LF − D. Slack = LS − ES.")


def p_pert():
    st.title("Analisis PERT")
    if not need():
        return
    show(pert_df(PT))
    st.subheader("Ringkasan PERT")
    st.dataframe(pert_summary_df(PT), hide_index=True)
    p = PT["prob"]
    st.info("Peluang tinggi: target aman." if p >= .9 else "Peluang sedang: awasi jalur kritis." if p >= .5
            else "Peluang rendah: target berisiko terlambat.")
    st.caption(f'TE = (a + 4m + b)/6, Varians = ((b − a)/6)², Z = (T − TE)/SD = ({P["target"]:g} − {PT["te"]:.2f}) / {PT["sd"]:.3f} '
               f'= {PT["z"]:.2f}. Asumsi: durasi aktivitas independen dan total durasi jalur kritis berdistribusi normal; '
               "jalur non-kritis yang nyaris kritis diabaikan sehingga peluang bisa terlalu optimis. "
               "Catatan: tabel Z lampiran dosen berisi luas dari 0 ke z, sehingga P(Z ≤ z) = 0,5 + nilai tabel.")


def p_gantt():
    st.title("Gantt Chart")
    if not need():
        return
    st.plotly_chart(gantt_fig(C, "Gantt Chart (jadwal awal berdasarkan CPM)"))
    st.download_button("Unduh Gantt Chart (PNG)", gantt_png_bytes(C, "Gantt Chart jadwal awal (CPM)"),
                       "gantt_chart_awal.png", "image/png", key="dl_gantt_awal")
    rows = sorted(C["rows"], key=lambda r: (r["ES"], r["id"]))
    st.dataframe(pd.DataFrame([{"Aktivitas": f'{r["id"]} {r["name"]}', "Mulai": r["ES"], "Selesai": r["EF"],
                                "Durasi": r["D"], "Tanggal mulai": tgl(r["ES"]), "Tanggal selesai": tgl(r["EF"]),
                                "Status": "Kritis" if r["Kritis"] else "Non-kritis"} for r in rows]), hide_index=True)


def p_sim():
    st.title("Simulasi Perubahan Durasi")
    if not need():
        return
    names = SC_NAMES
    method = st.radio("Metode simulasi", ["CPM", "PERT"], horizontal=True,
                      help="CPM: memakai durasi tetap. PERT: memakai waktu harapan (TE) dari a, m, b; "
                           "perubahan durasi menggeser a, m, dan b sekaligus sehingga TE, varians, Z, dan probabilitas dihitung ulang.")
    base = C if method == "CPM" else PT["P"]
    c1, c2, c3 = st.columns(3)
    sc = c1.selectbox("Skenario", [1, 2, 3], format_func=lambda k: f"{k}. {names[k]}")
    ids = [r["id"] for r in base["rows"] if r["Kritis"] == (sc != 1)]
    if not ids:
        st.warning("Tidak ada aktivitas yang sesuai untuk skenario ini.")
        return
    aid = c2.selectbox("Aktivitas", ids, key=f"aid{method}{sc}")
    delta = c3.number_input("Perubahan durasi (+/−)", value={1: 3.0, 2: 3.0, 3: -2.0}[sc], step=1.0, key=f"d{method}{sc}")
    if st.button("Jalankan simulasi"):
        if method == "CPM":
            after, extra = E.simulate(A, aid, delta), {}
        else:
            pa = E.simulate_pert(A, aid, delta, PT["target"])
            after, extra = pa["P"], dict(pb=PT, pa=pa)
        st.session_state.sim = {**(st.session_state.sim or {}),
                                (method, sc): dict(method=method, sc=sc, id=aid, delta=delta, before=base, after=after, **extra)}
    done = st.session_state.sim or {}
    st.caption("Skenario tersimpan untuk laporan: " + (", ".join(f"{m_} {s_}" for m_, s_ in sorted(done)) or "belum ada")
               + ". Jalankan ketiga skenario (CPM dan/atau PERT) agar semuanya masuk laporan.")
    S = done.get((method, sc))
    if not S:
        st.info("Skenario ini belum dijalankan dengan metode " + method + ". Pilih aktivitas dan perubahan durasi, lalu klik Jalankan simulasi.")
        return
    b, a = S["before"], S["after"]
    m = st.columns(4 if method == "PERT" else 3)
    m[0].metric(f"{'Durasi harapan TE' if method == 'PERT' else 'Durasi proyek'} ({unit})", f'{a["T"]:.2f}'.rstrip("0").rstrip("."), f'{a["T"] - b["T"]:+.2f}'.rstrip("0").rstrip("."), delta_color="inverse")
    if method == "PERT":
        m[3].metric(f"P(selesai ≤ {S['pb']['target']:g})", f"{S['pa']['prob'] * 100:.1f}%", f"{(S['pa']['prob'] - S['pb']['prob']) * 100:+.1f}%")
    m[1].metric("Aktivitas kritis", sum(r["Kritis"] for r in a["rows"]), sum(r["Kritis"] for r in a["rows"]) - sum(r["Kritis"] for r in b["rows"]), delta_color="off")
    m[2].metric("Jalur kritis baru", len(a["paths"]))
    st.info(sim_note(S))
    st.write("**Jalur kritis awal:** " + " | ".join(pstr(b)) + "  \n**Jalur kritis baru:** " + " | ".join(pstr(a)))
    show(sim_df(b, a).rename(columns={"Status baru": "Status"}))
    st.plotly_chart(gantt_fig(b, "Gantt awal"), key=f"sim_b{method}{sc}")
    st.plotly_chart(gantt_fig(a, f"Gantt setelah simulasi {method} skenario {sc}"), key=f"sim_a{method}{sc}")
    d1, d2 = st.columns(2)
    d1.download_button("Unduh Gantt awal (PNG)", gantt_png_bytes(b, f"Gantt awal ({method})"),
                       f"gantt_awal_{method}.png", "image/png", key=f"dl_b{method}{sc}")
    d2.download_button("Unduh Gantt setelah simulasi (PNG)",
                       gantt_png_bytes(a, f"Gantt setelah simulasi {method} skenario {sc}"),
                       f"gantt_{method}_skenario_{sc}.png", "image/png", key=f"dl_a{method}{sc}")
    if len(done) > 1:
        st.subheader("Perbandingan semua skenario")
        st.dataframe(sim_summary_df(done), hide_index=True)


def recommendations():
    crit = [r["id"] for r in C["rows"] if r["Kritis"]]
    near = sorted([r for r in C["rows"] if not r["Kritis"]], key=lambda r: r["Slack"])[:2]
    t = [f"Proyek diperkirakan selesai dalam {C['T']:g} {unit} (CPM) dengan jalur kritis {' | '.join(pstr(C))}.",
         f"Probabilitas selesai dalam target {P['target']:g} {unit} adalah {PT['prob'] * 100:.1f}% (PERT).",
         "Rekomendasi: prioritaskan pengawasan dan sumber daya pada aktivitas kritis (" + ", ".join(crit) + ")."]
    if near:
        t.append("Awasi juga aktivitas nyaris kritis: " + ", ".join(f'{r["id"]} (slack {r["Slack"]:g})' for r in near) + ".")
    for k, S in sorted((st.session_state.sim or {}).items()):
        t.append(f"Hasil simulasi {sim_title(S)}: " + sim_note(S))
    return t


def excel_bytes():
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        pd.DataFrame(list(P.items()), columns=["Item", "Nilai"]).to_excel(w, sheet_name="Proyek", index=False)
        pd.DataFrame([{"ID": x["id"], "Aktivitas": x["name"], "Predecessor": ",".join(x["pred"]), "Durasi CPM": x["d"],
                       "a": x["a"], "m": x["m"], "b": x["b"]} for x in A]).to_excel(w, sheet_name="Aktivitas", index=False)
        cpm_df(C).to_excel(w, sheet_name="CPM", index=False)
        pert_df(PT).to_excel(w, sheet_name="PERT", index=False)
        pert_summary_df(PT).to_excel(w, sheet_name="Ringkasan PERT", index=False)
        done = st.session_state.sim or {}
        if done:
            sim_summary_df(done).to_excel(w, sheet_name="Ringkasan Simulasi", index=False)
        for k, S in sorted(done.items()):
            sim_df(S["before"], S["after"]).to_excel(w, sheet_name=f"Simulasi {S['method']} {S['sc']}", index=False)
        for ws in w.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(45, max(len(str(c.value or "")) for c in col) + 2)
    return buf.getvalue()


def pdf_bytes():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    ss = getSampleStyleSheet()
    small = ss["BodyText"].clone("s", fontSize=7.5, leading=9)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=34, rightMargin=34, topMargin=34, bottomMargin=34)

    def fmt(v):
        return f"{v:.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)

    def tb(df, widths=None):
        data = [[Paragraph(f"<b>{html.escape(str(c))}</b>", small) for c in df.columns]]
        data += [[Paragraph(html.escape(fmt(v)), small) for v in row] for row in df.values.tolist()]
        t = Table(data, repeatRows=1, colWidths=widths)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9ebe1")),
                               ("GRID", (0, 0), (-1, -1), .25, colors.grey), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        return t

    h = lambda t: Paragraph(t, ss["Heading2"])
    p = lambda t: Paragraph(html.escape(t), ss["BodyText"])
    el = [Paragraph("Laporan Hasil Proyek", ss["Title"]), p(f'{P["id"]} · {P["name"]}'), p(P["desc"]),
          p(f'Mulai: {P["start"]} · Target: {P["target"]:g} {unit} · Jumlah aktivitas: {len(A)}'),
          h("1. Daftar aktivitas dan predecessor"),
          tb(pd.DataFrame([{"ID": x["id"], "Aktivitas": x["name"], "Predecessor": ",".join(x["pred"]) or "-",
                            "Durasi": x["d"], "a": x["a"], "m": x["m"], "b": x["b"]} for x in A]), [30, 170, 70, 50, 40, 40, 40]),
          h("2. Hasil CPM"), tb(cpm_df(C), [170, 40, 35, 35, 35, 35, 40, 60]),
          p(f'Durasi proyek: {C["T"]:g} {unit}. Jalur kritis: {" | ".join(pstr(C))}'),
          h("3. Hasil PERT"), tb(pert_df(PT), [150, 30, 30, 30, 40, 50, 40, 60]), Spacer(1, 6),
          tb(pert_summary_df(PT), [150, 300]),
          p("Asumsi: probabilitas memakai pendekatan distribusi normal untuk total durasi jalur kritis PERT."),
          h("4. Gantt Chart awal")]
    img, ratio = gantt_png(C)
    el.append(Image(img, width=500, height=500 / ratio))
    done = st.session_state.sim or {}
    if done:
        el += [h("5. Simulasi dan perbandingan jadwal"), tb(sim_summary_df(done), [32, 88, 34, 34, 34, 34, 30, 30, 30, 30, 30, 80])]
        for k, S in sorted(done.items()):
            el += [h(sim_title(S)), p(sim_note(S)),
                   p("Jalur kritis awal: " + " | ".join(pstr(S["before"]))),
                   p("Jalur kritis baru: " + " | ".join(pstr(S["after"]))),
                   tb(sim_df(S["before"], S["after"]), [120, 38, 38, 42, 42, 38, 38, 60, 60])]
            img2, r2 = gantt_png(S["after"], f"Gantt setelah simulasi {S['method']} skenario {S['sc']}")
            el.append(Image(img2, width=500, height=500 / r2))
    el.append(h("6. Kesimpulan dan rekomendasi"))
    el += [p("- " + t) for t in recommendations()]
    doc.build(el)
    return buf.getvalue()


def p_lap():
    st.title("Laporan")
    if not need():
        return
    st.caption("Laporan dibuat otomatis dari hasil analisis yang sedang tampil, termasuk simulasi terakhir (jika sudah dijalankan).")
    c = st.columns(4)
    c[0].download_button("Unduh PDF", pdf_bytes(), "laporan_proyek.pdf", "application/pdf")
    c[1].download_button("Unduh Excel", excel_bytes(), "laporan_proyek.xlsx",
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c[2].download_button("Unduh CSV (CPM)", cpm_df(C).to_csv(index=False), "hasil_cpm.csv", "text/csv")
    c[3].download_button("Unduh Gantt (PNG)", gantt_png_bytes(C, "Gantt Chart jadwal awal (CPM)"),
                         "gantt_chart_awal.png", "image/png")
    st.divider()
    st.header("1. Informasi proyek")
    st.dataframe(pd.DataFrame([("ID proyek", P["id"]), ("Nama proyek", P["name"]), ("Deskripsi", P["desc"]),
                               ("Tanggal mulai", P["start"]), ("Target", f'{P["target"]:g} {unit}'),
                               ("Jumlah aktivitas", str(len(A)))], columns=["Keterangan", "Nilai"]), hide_index=True)
    st.header("2. Daftar aktivitas dan predecessor")
    st.dataframe(pd.DataFrame([{"ID": x["id"], "Aktivitas": x["name"], "Predecessor": ",".join(x["pred"]) or "-",
                                "Durasi CPM": x["d"], "a": x["a"], "m": x["m"], "b": x["b"]} for x in A]), hide_index=True)
    st.header("3. Hasil CPM")
    show(cpm_df(C))
    st.write(f'**Durasi proyek:** {C["T"]:g} {unit}  \n**Jalur kritis:** ' + " | ".join(pstr(C)))
    st.header("4. Hasil PERT")
    show(pert_df(PT))
    st.dataframe(pert_summary_df(PT), hide_index=True)
    st.header("5. Gantt Chart")
    st.plotly_chart(gantt_fig(C, "Gantt Chart awal"))
    n = 6
    done = st.session_state.sim or {}
    if done:
        st.header("6. Hasil simulasi dan perbandingan jadwal")
        st.dataframe(sim_summary_df(done), hide_index=True)
        for k, S in sorted(done.items()):
            st.subheader(sim_title(S))
            st.info(sim_note(S))
            st.write("**Jalur kritis awal:** " + " | ".join(pstr(S["before"])) + "  \n**Jalur kritis baru:** " + " | ".join(pstr(S["after"])))
            show(sim_df(S["before"], S["after"]).rename(columns={"Status baru": "Status"}))
            st.plotly_chart(gantt_fig(S["after"], f"Gantt setelah simulasi {S['method']} skenario {S['sc']}"), key=f"lap_g{k[0]}{k[1]}")
        n = 7
    st.header(f"{n}. Kesimpulan dan rekomendasi")
    for t in recommendations():
        st.write("- " + t)


PAGES = {"🏠 Dashboard": p_dashboard, "📁 Manajemen Proyek": p_proyek, "📋 Data Aktivitas": p_aktivitas,
         "🔗 Jaringan Proyek": p_net, "⏰ Analisis CPM": p_cpm, "📊 Analisis PERT": p_pert,
         "📅 Gantt Chart": p_gantt, "🎯 Simulasi": p_sim, "📑 Laporan": p_lap}
with st.sidebar:
    st.markdown("### 🌷 Manajemen Proyek")
    page = st.radio("Menu", list(PAGES), label_visibility="collapsed")
    st.markdown("**Proyek Aktif**")
    st.selectbox("Proyek aktif", [P["name"]], label_visibility="collapsed")
PAGES[page]()