"""Small controls for the legacy reference comparison; run this file from any directory."""
import unittest
from PIL import Image
from audit_legacy_sprite_references import palette_pattern


class ReferenceIdentity(unittest.TestCase):
    def test_recolor_and_unused_rgb_do_not_create_a_new_pattern(self):
        a = Image.new("RGBA", (3, 1))
        b = a.copy()
        a.putdata([(1, 2, 3, 0), (44, 55, 66, 255), (44, 55, 66, 255)])
        b.putdata([(0, 0, 0, 0), (77, 88, 99, 255), (77, 88, 99, 255)])
        self.assertEqual(palette_pattern(a), palette_pattern(b))

    def test_interior_placement_matters_even_with_same_silhouette(self):
        a = Image.new("RGBA", (4, 1), "white")
        b = a.copy()
        a.putpixel((1, 0), (0, 0, 0, 255))
        b.putpixel((2, 0), (0, 0, 0, 255))
        self.assertEqual(a.getchannel("A").tobytes(), b.getchannel("A").tobytes())
        self.assertNotEqual(palette_pattern(a), palette_pattern(b))


if __name__ == "__main__":
    unittest.main()
