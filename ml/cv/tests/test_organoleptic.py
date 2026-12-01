import unittest

import pandas as pd

from ml.cv.organoleptic import daily_scores, not_fresh, parse_table


def row(*cells):
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


TABLE = (
    "<article><table-wrap><label>Table 3</label><table>"
    + row("Day", "Sess.", "Mackerel", "Tilapia", "Tuna")
    + row(1, 1, *["-"] * 18)
    + row(2, *([9] * 6 + [8] * 6 + [9] * 6))
    + row(2, 1, *([5] * 6 + [7] * 6 + [0] + [6] * 5))
    + row("", 2, *([5] * 18))
    + "</table></table-wrap></article>"
)


class SkorOrganoleptikTest(unittest.TestCase):
    def test_hari_mengikuti_baris_sebelumnya_dan_nol_diabaikan(self):
        scores = parse_table(TABLE)
        self.assertEqual(sorted(scores["day"].unique()), [1, 2])
        self.assertEqual(len(scores), 4 * 3)
        tuna = scores[(scores["day"] == 2) & (scores["session"] == 1) & (scores["species"] == "tuna")]
        self.assertTrue(pd.isna(tuna["eye"].iloc[0]))

    def test_label_mengikuti_batas_tujuh(self):
        daily = daily_scores(parse_table(TABLE))
        frame = pd.DataFrame({"species": ["mackerel", "tilapia", "mackerel"], "day": [1, 1, 2]})
        self.assertEqual(not_fresh(frame, daily).tolist(), [0, 0, 1])
        with self.assertRaises(ValueError):
            not_fresh(pd.DataFrame({"species": ["tuna"], "day": [9]}), daily)


if __name__ == "__main__":
    unittest.main()
