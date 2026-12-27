import json, os, tempfile, unittest
import guncelle as g


def net(brand, n, start=1):
    return {i: [i, f"{brand} {i}", brand, 39.0, 32.0, "CCS:1:120", "Adres"] for i in range(start, start + n)}


class Test(unittest.TestCase):
    def test_new_and_removed_stations(self):
        out, s = g.merge({"ZES": net("ZES", 100)}, {"ZES": net("ZES", 95, 10), "WAT": net("WAT", 3, 900)}, set(), {}, "2027-01-02")
        self.assertEqual((len(out["ZES"]), len(out["WAT"])), (95, 3))
        self.assertNotIn(1, out["ZES"])
        self.assertEqual(s["ZES"], {"istasyon": 95, "son": "2027-01-02", "az": 0})

    def test_silent_network_keeps_its_stations(self):
        state = {"ZES": {"istasyon": 100, "son": "2027-01-01", "az": 0}}
        out, s = g.merge({"ZES": net("ZES", 100)}, {}, {"ZES"}, state, "2027-01-02")
        self.assertEqual(len(out["ZES"]), 100)
        self.assertEqual(s["ZES"]["son"], "2027-01-01")

    def test_sudden_drop_is_accepted_only_on_third_night(self):
        old, state = {"ZES": net("ZES", 100)}, {}
        for night, expected in ((1, 100), (2, 100), (3, 20)):
            old, state = g.merge(old, {"ZES": net("ZES", 20)}, set(), state, f"2027-01-0{night}")
            self.assertEqual(len(old["ZES"]), expected, night)
        self.assertEqual(state["ZES"]["az"], 0)

    def test_closed_network_disappears_on_third_night(self):
        old, state = {"X": net("X", 30)}, {}
        for _ in range(3):
            old, state = g.merge(old, {}, set(), state, "2027-01-02")
        self.assertEqual((old, state), ({}, {}))

    def run_main(self, answers, argv=()):
        """main() geçici klasörde, uydurma yanıtlarla. Dönüş: yazılan liste (yoksa None)."""
        g.ask, g.GAP = lambda no: answers.get(no), 0
        g.sys.argv = ["guncelle.py", *argv]
        try:
            g.main()
        except SystemExit as e:
            self.assertIn("::error::", str(e))
        return g.load(g.OUT, None)

    def raw(self, no, n, start):
        return [{"sarjIstasyonuNo": str(i), "sarjIstasyonuAdi": "ÖRNEK DURAK", "marka": "", "sarjAgiIsletmecisiLisansNo": "ŞH/" + no,
                 "enlem": "38.5", "boylam": "32.5", "hizmetSekli": "HALKA AÇIK", "adres": "A Mahallesi Meram / KONYA",
                 "soketler": [{"soketTuru": "DC", "soketTipi": "CCS", "soketGucu": "120"}]} for i in range(start, start + n)]

    def test_main_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            g.OUT, g.STATE = os.path.join(d, "l.json"), os.path.join(d, "d.json")
            self.assertIsNone(self.run_main({}), "servis kapalıyken dosya yazılmaz")
            good = {no: self.raw(no, 100, 1 + 1_000 * i) for i, no in enumerate(g.NAMES)}
            first = self.run_main(good)
            self.assertEqual(len(first["rows"]), 3_500)
            self.assertIn("Shell Recharge", first["brands"])
            self.assertEqual(self.run_main({}), first, "sonra da eldeki liste kalır")
            self.assertEqual(self.run_main({no: a for i, (no, a) in enumerate(good.items()) if i % 5 == 0}), first, "çoğu susunca gün de ilerlemez")
            half = {no: a if i % 3 else None for i, (no, a) in enumerate(good.items())}
            self.assertEqual(self.run_main(half)["rows"], first["rows"])
            one = self.run_main({"11828/00127": self.raw("11828/00127", 101, 1)}, ["--yalniz", "11828/00127"])
            self.assertEqual(len(one["rows"]), 3_501)

    def test_partial_run_judges_places_against_the_whole_list(self):
        """Bir ağ tek başına sorulunca çevresi boş görünür; doğru istasyon yanlış sayılıp atılmamalı."""
        no = "11828/00127"
        with tempfile.TemporaryDirectory() as d:
            g.OUT, g.STATE = os.path.join(d, "l.json"), os.path.join(d, "d.json")
            self.run_main({n: self.raw(n, 100, 1 + 1_000 * i) for i, n in enumerate(g.NAMES)})
            # Beş Shell uzakta, biri öteki ağların yanında.
            far = [{**s, "enlem": "36.6"} for s in self.raw(no, 6, 90_001)]
            near = self.raw(no, 1, 90_100) + [{**s, "enlem": "41.5"} for s in self.raw(no, 1, 90_200)]
            g.merge, keep = (lambda old, new, *a: (seen.update(new), keep(old, new, *a))[1]), g.merge
            seen = {}
            try:
                self.run_main({no: far + near}, ["--yalniz", no])
            finally:
                g.merge = keep
            self.assertIn(90_100, seen["Shell Recharge"])
            self.assertNotIn(90_200, seen["Shell Recharge"])


if __name__ == "__main__":
    unittest.main()
