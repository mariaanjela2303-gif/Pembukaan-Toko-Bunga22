"""Pengujian & validasi: jalankan dengan `python tests.py`.
Hasil mesin dibandingkan dengan perhitungan manual (contoh rumah sakit dari materi dan studi kasus toko bunga)."""
import engine as E


def mk(i, pred, d, a=None, m=None, b=None):
    return dict(id=i, name=i, pred=E.parse_pred(pred), d=d, a=a or d, m=m or d, b=b or d)


HOSP = [mk("A", "", 2), mk("B", "", 3), mk("C", "A", 2), mk("D", "A,B", 4),
        mk("E", "C", 4), mk("F", "C", 3), mk("G", "D,E", 5), mk("H", "F,G", 2)]


def test_cpm_rumah_sakit():
    C = E.cpm(HOSP)
    assert C["T"] == 15
    assert C["paths"] == [["A", "C", "E", "G", "H"]]
    assert {i: C["m"][i]["Slack"] for i in "BDF"} == {"B": 1, "D": 1, "F": 6}
    assert (C["m"]["G"]["ES"], C["m"]["G"]["LF"]) == (8, 13)


def test_cpm_toko_bunga():
    C = E.cpm(E.DEFAULT_ACTS)
    assert C["T"] == 18
    assert C["paths"] == [["A", "B", "E", "K", "L"]]
    assert C["m"]["J"]["Slack"] == 1
    assert sum(C["m"][i]["D"] for i in C["paths"][0]) == C["T"]


def test_pert():
    P = E.pert(E.DEFAULT_ACTS, 20)
    assert abs(P["te"] - 18.1667) < 1e-3 and abs(P["var"] - 1.1389) < 1e-3
    assert abs(P["z"] - 1.718) < 0.01 and 0.95 < P["prob"] < 0.96
    z = E.pert(HOSP, 18)  # contoh materi: z = 3/0.6618 = 4.54
    assert z["prob"] > 0.99999 or z["sd"] == 0


def test_validasi():
    base = [mk("A", "", 2), mk("B", "A", 3)]
    assert E.validate(base) == []
    assert E.validate([mk("A", "", -1)])                      # durasi negatif
    assert E.validate([mk("A", "Z", 2)])                      # predecessor tidak ada
    assert E.validate([mk("A", "", 2), mk("A", "", 2)])       # ID duplikat
    assert E.validate([mk("A", "B", 2), mk("B", "A", 2)])     # siklus
    assert E.validate([mk("A", "", 2, 3, 2, 4)])              # a <= m <= b


def test_simulasi():
    b = E.cpm(E.DEFAULT_ACTS)
    assert E.simulate(E.DEFAULT_ACTS, "J", 1)["T"] == 18       # non-kritis dalam slack
    assert E.simulate(E.DEFAULT_ACTS, "J", 3)["T"] == 20       # melewati slack -> J kritis
    assert E.simulate(E.DEFAULT_ACTS, "E", 3)["T"] == 21       # kritis diperpanjang
    assert E.simulate(E.DEFAULT_ACTS, "E", -2)["T"] == 17        # hanya turun 1: jalur A-C-I-J-L menjadi kritis


def test_simulasi_pert():
    """Simulasi menggeser a, m, b sehingga PERT ikut berubah (A kritis +3 -> TE 18,17 menjadi 21,17)."""
    new = E.simulate_acts(E.DEFAULT_ACTS, "A", 3)
    a = next(x for x in new if x["id"] == "A")
    assert (a["d"], a["a"], a["m"], a["b"]) == (6, 5, 6, 7)
    assert E.validate(new) == []
    b, p = E.pert(E.DEFAULT_ACTS, 20), E.pert(new, 20)
    assert abs(b["te"] - 18.1667) < 1e-3 and abs(p["te"] - 21.1667) < 1e-3
    assert abs(p["var"] - b["var"]) < 1e-9 and p["prob"] < 0.2
    assert E.simulate(E.DEFAULT_ACTS, "A", 3)["T"] == 21


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("OK  ", n)