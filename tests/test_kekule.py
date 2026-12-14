"""Tests for tools/kekule.py — line generations, sub-site branches, neutral people, and colors."""
import unittest

from helpers import load_tool

ke = load_tool("kekule")


class TestKekule(unittest.TestCase):
    def test_line_gen_from_keys(self):
        self.assertEqual(ke.line_gen({8: "A", 15: "B"}), 3)
        self.assertEqual(ke.line_gen({16: "A", 31: "B"}), 4)
        self.assertEqual(ke.line_gen({}), 3)
        with self.assertRaises(ValueError):
            ke.line_gen({8: "A", 16: "B"})

    def test_line_of(self):
        for k in (8, 15, 16, 37, 412, 23901):
            self.assertEqual(ke.line_of(k, 3), k >> (k.bit_length() - 1 - 3))
        self.assertIsNone(ke.line_of(5, 3))
        self.assertEqual(ke.line_of(412 + 256, 4), 20)

    def test_in_branch_and_renumber_for_sides_2_and_3(self):
        for side in (2, 3):
            for k in range(1, 3000):
                expected = k >= 2 and (k >> (k.bit_length() - 2)) == side
                self.assertEqual(ke.in_branch(k, side), expected, k)
                if expected:
                    bits = k.bit_length()
                    self.assertEqual(ke.renumber(k, side), k - (side << (bits - 2)) + (1 << (bits - 2)))
                    self.assertEqual(ke.old_number(ke.renumber(k, side), side), k)

    def test_deeper_branch(self):
        self.assertEqual(ke.renumber(4, 4), 1)
        self.assertEqual(ke.renumber(8, 4), 2)
        self.assertEqual(ke.renumber(19, 4), 7)
        self.assertFalse(ke.in_branch(12, 4))
        self.assertTrue(ke.in_branch(13 * 8 + 5, 13))
        with self.assertRaises(ValueError):
            ke.renumber(12, 4)

    def test_neutral_people(self):
        self.assertEqual(ke.neutral_people(2), {1, 3})
        self.assertEqual(ke.neutral_people(3), {1, 2})
        self.assertEqual(ke.neutral_people(4), {1, 2, 3, 5})
        self.assertEqual(ke.neutral_people(7), {1, 2, 3, 6})

    def test_side(self):
        self.assertIsNone(ke.side(1))
        self.assertEqual(ke.side(2), 0)
        self.assertEqual(ke.side(3), 1)
        self.assertEqual(ke.side(4), 0)
        self.assertEqual(ke.side(6), 1)
        self.assertEqual(ke.side(8), 0)
        self.assertEqual(ke.side(12), 1)

    def test_line_colors_first_eight_match_v010(self):
        v010 = {
            8: "#D49A3E", 9: "#CF6F52", 10: "#C46482", 11: "#8F7CC0",
            12: "#5E93C8", 13: "#4FA48F", 14: "#7FAA55", 15: "#B9A93E",
        }
        self.assertEqual(ke.line_colors({k: "" for k in range(8, 16)}), v010)
        sixteen = ke.line_colors({k: "" for k in range(16, 32)})
        self.assertEqual([sixteen[k] for k in range(16, 24)], list(v010.values()))
        self.assertEqual(len(set(sixteen.values())), 16)


if __name__ == "__main__":
    unittest.main()
