"""Mesin perhitungan CPM, PERT, validasi, dan simulasi (tanpa dependensi luar)."""
import math

DEFAULT_PROJ = {"id": "PRJ-001", "name": "Pembukaan Toko Bunga Florette",
                "desc": "Persiapan dari riset lokasi sampai grand opening toko bunga.",
                "start": "2026-12-14", "target": 20, "unit": "hari"}
_RAW = [("A", "Riset pasar dan lokasi", "", 3, 2, 3, 4), ("B", "Sewa tempat dan izin usaha", "A", 5, 3, 5, 7),
        ("C", "Desain interior toko", "A", 4, 3, 4, 5), ("D", "Kontrak supplier bunga", "A", 4, 2, 4, 6),
        ("E", "Renovasi dan dekorasi", "B,C", 7, 5, 7, 9), ("F", "Beli kulkas bunga dan peralatan", "C", 3, 2, 3, 4),
        ("G", "Pesan stok bunga awal", "D,F", 3, 2, 3, 6), ("H", "Rekrut dan latih florist", "B", 5, 4, 5, 6),
        ("I", "Buat website dan katalog", "C", 6, 4, 6, 8), ("J", "Foto produk dan promosi", "G,I", 3, 2, 3, 4),
        ("K", "Tata toko dan stok", "E,G,H", 2, 1, 2, 3), ("L", "Grand opening", "J,K", 1, 1, 1, 2)]


def parse_pred(s):
    if s is None:
        return []
    return [p.strip().upper() for p in str(s).replace(";", ",").split(",") if p.strip() not in ("", "-")]


DEFAULT_ACTS = [dict(id=i, name=n, pred=parse_pred(p), d=d, a=a, m=m, b=b) for i, n, p, d, a, m, b in _RAW]


def _ok(v):
    return isinstance(v, (int, float)) and not math.isnan(v)


def topo(acts):
    ids = [x["id"] for x in acts]
    indeg = {i: 0 for i in ids}
    succ = {i: [] for i in ids}
    for x in acts:
        for p in x["pred"]:
            if p in succ:
                succ[p].append(x["id"])
                indeg[x["id"]] += 1
    q = [i for i in ids if indeg[i] == 0]
    order = []
    while q:
        i = q.pop(0)
        order.append(i)
        for s in succ[i]:
            indeg[s] -= 1
            if indeg[s] == 0:
                q.append(s)
    return order if len(order) == len(ids) else None


def validate(acts):
    """Mengembalikan daftar pesan kesalahan (kosong jika data valid)."""
    if not acts:
        return ["Belum ada aktivitas."]
    errs, seen, ids = [], set(), [x["id"] for x in acts]
    for x in acts:
        i = x["id"]
        if not i:
            errs.append("ID aktivitas tidak boleh kosong.")
            continue
        if i in seen:
            errs.append(f"ID {i} duplikat.")
        seen.add(i)
        for p in x["pred"]:
            if p == i:
                errs.append(f"{i}: tidak boleh menjadi predecessor dirinya sendiri.")
            elif p not in ids:
                errs.append(f"{i}: predecessor {p} tidak ditemukan.")
        if not all(_ok(x[k]) and x[k] >= 0 for k in ("d", "a", "m", "b")):
            errs.append(f"{i}: durasi atau estimasi a, m, b kosong atau negatif.")
        elif x["d"] <= 0:
            errs.append(f"{i}: durasi CPM harus lebih dari 0.")
        elif not (x["a"] <= x["m"] <= x["b"]):
            errs.append(f"{i}: syarat a <= m <= b tidak terpenuhi.")
    if not errs and topo(acts) is None:
        errs.append("Terdeteksi hubungan siklus. Periksa predecessor.")
    return errs


def with_te(acts):
    out = []
    for x in acts:
        y = dict(x)
        y["te"] = (x["a"] + 4 * x["m"] + x["b"]) / 6
        y["sd"] = (x["b"] - x["a"]) / 6
        y["var"] = y["sd"] ** 2
        out.append(y)
    return out


def cpm(acts, key="d"):
    """Forward pass, backward pass, slack, dan semua jalur kritis."""
    m = {x["id"]: dict(x) for x in acts}
    order = topo(acts)
    succ = {i: [] for i in m}
    for x in acts:
        for p in x["pred"]:
            succ[p].append(x["id"])
    for i in order:
        n = m[i]
        n["D"] = n[key]
        n["ES"] = max([m[p]["EF"] for p in n["pred"]], default=0.0)
        n["EF"] = n["ES"] + n["D"]
    T = max(n["EF"] for n in m.values())
    for i in reversed(order):
        n = m[i]
        n["LF"] = min([m[s]["LS"] for s in succ[i]], default=T)
        n["LS"] = n["LF"] - n["D"]
        n["Slack"] = n["LS"] - n["ES"]
    for n in m.values():
        for k in ("D", "ES", "EF", "LS", "LF", "Slack"):
            n[k] = round(n[k], 4)
        n["Kritis"] = abs(n["Slack"]) < 1e-6
    T = round(T, 4)
    paths = []

    def dfs(i, p):
        p = p + [i]
        nxt = [s for s in succ[i] if m[s]["Kritis"] and abs(m[s]["ES"] - m[i]["EF"]) < 1e-6]
        if not nxt and abs(m[i]["EF"] - T) < 1e-6:
            paths.append(p)
        for s in nxt:
            dfs(s, p)

    for i in order:
        if m[i]["Kritis"] and not m[i]["pred"]:
            dfs(i, [])
    return dict(m=m, order=order, succ=succ, T=T, paths=paths, rows=[m[i] for i in order])


def pert(acts, target):
    P = cpm(with_te(acts), "te")
    best = max(P["paths"], key=lambda p: sum(P["m"][i]["var"] for i in p))
    var = sum(P["m"][i]["var"] for i in best)
    sd = math.sqrt(var)
    z = (target - P["T"]) / sd if sd > 0 else (math.inf if target >= P["T"] else -math.inf)
    prob = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    return dict(P=P, path=best, var=var, sd=sd, z=z, prob=prob, te=P["T"], target=target)


def simulate(acts, act_id, delta):
    new = [dict(x) for x in acts]
    for x in new:
        if x["id"] == act_id:
            x["d"] = max(0.5, round(x["d"] + delta, 4))
    return cpm(new)


def simulate_pert(acts, act_id, delta, target):
    """Simulasi metode PERT: a, m, b aktivitas digeser sebesar delta (TE ikut bergeser sebesar delta,
    varians tetap). Mengembalikan hasil pert() lengkap (TE proyek, SD, Z, probabilitas)."""
    new = [dict(x) for x in acts]
    for x in new:
        if x["id"] == act_id:
            te = (x["a"] + 4 * x["m"] + x["b"]) / 6
            eff = max(delta, 0.5 - te, -x["a"])
            for k in ("a", "m", "b"):
                x[k] = round(x[k] + eff, 4)
    return pert(new, target)


def sim_text(b, a, act_id, delta):
    x, dT = b["m"][act_id], round(a["T"] - b["T"], 4)
    t = (f"Aktivitas {act_id} ({'kritis' if x['Kritis'] else 'non-kritis, slack ' + str(round(x['Slack'], 2))}) diubah "
         f"{delta:+g}. Durasi proyek {round(b['T'], 2):g} menjadi {round(a['T'], 2):g} ({round(dT, 2):+g}).")
    if not x["Kritis"] and dT == 0:
        t += " Perubahan masih berada dalam slack sehingga durasi proyek tidak berubah."
    if dT != 0 and abs(dT) < abs(delta):
        t += " Dampak lebih kecil dari perubahan durasi karena jalur lain ikut menjadi kritis."
    if not x["Kritis"] and a["m"][act_id]["Kritis"]:
        t += f" Aktivitas {act_id} menjadi kritis."
    ch = [i for i in a["order"] if a["m"][i]["Kritis"] != b["m"][i]["Kritis"]]
    if ch:
        t += " Status kritis berubah pada: " + ", ".join(ch) + "."
    return t