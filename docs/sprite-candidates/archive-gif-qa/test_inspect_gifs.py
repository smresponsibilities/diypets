import io
import unittest

from PIL import Image, ImageDraw
from inspect_gifs import decode

def gif(positions, times, bg):
    frames=[]
    for x in positions:
        im=Image.new("RGBA",(16,16),bg)
        ImageDraw.Draw(im).rectangle((x,4,x+2,8), fill="#ffa442")
        frames.append(im)
    out=io.BytesIO()
    frames[0].save(out,format="GIF",save_all=True,
                   append_images=frames[1:],duration=times,loop=0,disposal=2,optimize=False)
    out.seek(0)
    return out

class AuditTests(unittest.TestCase):
    def test_duplicate_wrap_even_with_different_holds(self):
        a=decode(gif([3,7,3],[140,180,220],(0,0,0,0)))
        self.assertEqual(a["repeated_frame_groups"],[[1,3]])
        self.assertEqual(a["duration_ms"],[140,180,220])
        self.assertEqual(a["rgba_wrap_pixels"],0)
        self.assertTrue(a["zero_alpha_corners_all_frames"])

    def test_opaque_backdrop_is_not_valid_sprite_transparency(self):
        a=decode(gif([3,7],[140,140],(0,0,0,255)))
        self.assertEqual(a["unique"],2)
        self.assertFalse(a["zero_alpha_corners_all_frames"])
        self.assertIsNone(a["foot_row_if_transparent"])

    def test_decode_detects_larger_wrap_than_adjacent(self):
        a=decode(gif([3,4,5],[140]*3,(0,0,0,0)))
        self.assertEqual(a["frames"],3)
        self.assertGreater(a["rgba_wrap_pixels"],a["max_adjacent_pixels"])

    def test_corrupt_input_fails(self):
        with self.assertRaises(OSError):
            decode(io.BytesIO(b"GIF89a"))

if __name__=="__main__":
    unittest.main()
