import json, os, tempfile, unittest
import guncelle as g


def net(brand, n, start=1):
    return {i: [i, f"{brand} {i}", brand, 39.0, 32.0, "CCS:1:120", "Adres"] for i in range(start, start + n)}


class Test(unittest.TestCase):
    def test_new_and_removed_stations(self):
        out, s = g.merge({"ZES": net("ZES", 100)}, {"ZES": net("ZES", 95, 10), "WAT": net("WAT", 3, 900)}, {}, "2027-01-02")
        self.assertEqual((len(out["ZES"]), len(out["WAT"])), (95, 3))
        self.assertNotIn(1, out["ZES"])
        self.assertEqual(s["ZES"], {"istasyon": 95, "son": "2027-01-02", "az": 0})

    def test_sudden_drop_is_accepted_only_on_third_night(self):
        old, state = {"ZES": net("ZES", 100)}, {}
        for night, expected in ((1, 100), (2, 100), (3, 20)):
            old, state = g.merge(old, {"ZES": net("ZES", 20)}, state, f"2027-01-0{night}")
            self.assertEqual(len(old["ZES"]), expected, night)
        self.assertEqual(state["ZES"]["az"], 0)

    def test_closed_network_disappears_on_third_night(self):
        old, state = {"X": net("X", 30)}, {}
        for _ in range(3):
            old, state = g.merge(old, {}, state, "2027-01-02")
        self.assertEqual((old, state), ({}, {}))

    def run_main(self, answer, argv=()):
        """main() geçici klasörde, uydurma yanıtla. Dönüş: yazılan liste (yoksa None)."""
        g.ask = lambda: answer
        g.sys.argv = ["guncelle.py", *argv]
        try:
            g.main()
        except SystemExit as e:
            self.assertIn("::error::", str(e))
        return g.load(g.OUT, None)

    def raw(self, no, n, start, **more):
        return [{"sarjIstasyonuNo": str(i), "sarjIstasyonuAdi": "ÖRNEK DURAK", "marka": "", "sarjAgiIsletmecisiLisansNo": "ŞH/" + no,
                 "enlem": "38.5", "boylam": "32.5", "hizmetSekli": "HALKA AÇIK", "adres": "A Mahallesi Meram / KONYA",
                 "soketler": [{"soketTuru": "DC", "soketTipi": "CCS", "soketGucu": "120"}], **more} for i in range(start, start + n)]

    def test_main_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            g.OUT, g.STATE = os.path.join(d, "l.json"), os.path.join(d, "d.json")
            self.assertIsNone(self.run_main(None), "servis kapalıyken dosya yazılmaz")
            good = [s for i, no in enumerate(list(g.NAMES)[:35]) for s in self.raw(no, 100, 1 + 1_000 * i)]
            first = self.run_main(good)
            self.assertEqual(len(first["rows"]), 3_500)
            self.assertIn("Shell Recharge", first["brands"])
            self.assertEqual(self.run_main(None), first, "sonra da eldeki liste kalır")
            self.assertEqual(self.run_main(good[:3_000]), first, "yarım yanıt listeyi küçültemez")
            # Adı tabloda olmayan yeni ağ kendi markasıyla girer, özel istasyon girmez.
            more = self.run_main(good + self.raw("99999/1", 3, 90_001, marka="YENİ ŞARJ") + self.raw("99999/1", 2, 90_101, hizmetSekli="OZEL"))
            self.assertEqual(len(more["rows"]), 3_503)
            self.assertIn("Yeni Şarj", more["brands"])

    def test_names_are_unique_per_licence_line(self):
        lines = g.LICENSES.splitlines()
        self.assertEqual(len(g.NAMES), len(lines))
        self.assertEqual(g.NAMES["12326-1/00174"], "MyPower")

    def test_station_far_from_its_city_is_dropped(self):
        rows = [[i, "X", "X", 38.5, 32.5, "", "Meram / KONYA"] for i in range(8)] + [[9, "X", "X", 41.5, 32.5, "", "Meram / KONYA"]]
        self.assertEqual(g.misplaced(rows), {8})


if __name__ == "__main__":
    unittest.main()
